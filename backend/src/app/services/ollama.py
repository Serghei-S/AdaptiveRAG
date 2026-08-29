from __future__ import annotations

import asyncio
from typing import Any

import httpx

from app.core.config import Settings
from app.observability.metrics import (
    OLLAMA_GENERATION_DURATION,
    OLLAMA_SWITCHES,
    OLLAMA_TOKENS,
    OLLAMA_TOKENS_PER_SECOND,
    observe_runtime,
)
from app.schemas.models import ModelTier


class OllamaModelError(RuntimeError):
    pass


def resolve_model(settings: Settings, tier: ModelTier) -> str:
    return settings.ollama_base_model if tier == "base" else settings.ollama_large_model


def runtime_model(payload: dict[str, Any]) -> dict[str, Any]:
    size = int(payload.get("size") or 0)
    size_vram = int(payload.get("size_vram") or 0)
    vram_percent = round(size_vram / size * 100, 1) if size else 0.0
    cpu_percent = max(0.0, round(100.0 - vram_percent, 1))

    if vram_percent >= 99.5:
        processor = "100% GPU"
    elif vram_percent <= 0.5:
        processor = "100% CPU"
    else:
        processor = f"{cpu_percent:g}% CPU / {vram_percent:g}% GPU"

    return {
        "name": payload.get("name") or payload.get("model") or "unknown",
        "size_bytes": size,
        "size_vram_bytes": size_vram,
        "vram_percent": vram_percent,
        "processor": processor,
        "context_length": payload.get("context_length"),
        "expires_at": payload.get("expires_at"),
    }


class OllamaModelManager:
    def __init__(
        self,
        *,
        client: httpx.AsyncClient,
        settings: Settings,
        lock: asyncio.Lock,
    ) -> None:
        self.client = client
        self.settings = settings
        self.lock = lock
        self.timeout = httpx.Timeout(settings.ollama_load_timeout_seconds)

    async def _request(
        self,
        method: str,
        path: str,
        *,
        json: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        try:
            response = await self.client.request(
                method,
                f"{self.settings.ollama_base_url}{path}",
                json=json,
                timeout=self.timeout,
            )
            response.raise_for_status()
            return response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise OllamaModelError(f"Ollama request failed for {path}: {exc}") from exc

    async def installed_names(self) -> set[str]:
        payload = await self._request("GET", "/api/tags")
        return {
            str(model.get("name") or model.get("model"))
            for model in payload.get("models", [])
            if model.get("name") or model.get("model")
        }

    async def running(self) -> list[dict[str, Any]]:
        payload = await self._request("GET", "/api/ps")
        running = [runtime_model(model) for model in payload.get("models", [])]
        observe_runtime(running[0] if running else None)
        return running

    async def catalog(self) -> dict[str, Any]:
        installed = await self.installed_names()
        running = await self.running()
        active_names = {model["name"] for model in running}
        roles = []
        for tier in ("base", "large"):
            name = resolve_model(self.settings, tier)
            roles.append(
                {
                    "tier": tier,
                    "name": name,
                    "installed": name in installed,
                    "active": name in active_names,
                }
            )
        return {
            "roles": roles,
            "running": running,
            "policy": "single-loaded-model; explicit unload before tier switch",
        }

    async def _unload(self, model: str) -> None:
        if model == self.settings.ollama_embedding_model:
            await self._request(
                "POST",
                "/api/embed",
                json={"model": model, "input": "", "keep_alive": 0},
            )
        else:
            await self._request(
                "POST",
                "/api/generate",
                json={"model": model, "prompt": "", "stream": False, "keep_alive": 0},
            )

    async def _switch_unlocked(self, tier: ModelTier) -> dict[str, Any]:
        target = resolve_model(self.settings, tier)
        OLLAMA_SWITCHES.labels(tier).inc()
        installed = await self.installed_names()
        if target not in installed:
            raise OllamaModelError(f"Model {target!r} is not installed. Run: ollama pull {target}")

        running = await self.running()
        unloaded: list[str] = []
        for model in running:
            if model["name"] != target:
                await self._unload(model["name"])
                unloaded.append(model["name"])

        await self._request(
            "POST",
            "/api/generate",
            json={
                "model": target,
                "prompt": "",
                "stream": False,
                "keep_alive": self.settings.ollama_keep_alive,
                "options": {"num_ctx": self.settings.ollama_num_ctx},
            },
        )
        active = await self.running()
        selected = next((model for model in active if model["name"] == target), None)
        if selected is None:
            raise OllamaModelError(f"Ollama did not report {target!r} as loaded")
        return {"tier": tier, "model": target, "unloaded": unloaded, "runtime": selected}

    async def embed(self, texts: list[str], *, unload_after: bool = False) -> list[list[float]]:
        if not texts:
            return []

        model = self.settings.ollama_embedding_model
        async with self.lock:
            installed = await self.installed_names()
            if model not in installed:
                raise OllamaModelError(
                    f"Embedding model {model!r} is not installed. Run: ollama pull {model}"
                )

            for running_model in await self.running():
                if running_model["name"] != model:
                    await self._unload(running_model["name"])

            payload = await self._request(
                "POST",
                "/api/embed",
                json={
                    "model": model,
                    "input": texts,
                    "dimensions": self.settings.ollama_embedding_dimensions,
                    "truncate": True,
                    "keep_alive": 0 if unload_after else self.settings.ollama_keep_alive,
                },
            )
            embeddings = payload.get("embeddings") or []
            if len(embeddings) != len(texts):
                raise OllamaModelError(
                    f"Ollama returned {len(embeddings)} embeddings for {len(texts)} texts"
                )
            if any(
                len(vector) != self.settings.ollama_embedding_dimensions
                for vector in embeddings
            ):
                raise OllamaModelError("Ollama returned an unexpected embedding dimension")
            return [[float(value) for value in vector] for vector in embeddings]

    async def switch(self, tier: ModelTier) -> dict[str, Any]:
        async with self.lock:
            return await self._switch_unlocked(tier)

    async def chat(
        self,
        *,
        tier: ModelTier,
        prompt: str,
        system: str | None,
        max_tokens: int,
        think: bool,
        unload_after: bool,
    ) -> dict[str, Any]:
        async with self.lock:
            switched = await self._switch_unlocked(tier)
            messages: list[dict[str, str]] = []
            if system:
                messages.append({"role": "system", "content": system})
            messages.append({"role": "user", "content": prompt})

            payload = await self._request(
                "POST",
                "/api/chat",
                json={
                    "model": switched["model"],
                    "messages": messages,
                    "stream": False,
                    "think": think,
                    "keep_alive": 0 if unload_after else self.settings.ollama_keep_alive,
                    "options": {
                        "num_ctx": self.settings.ollama_num_ctx,
                        "num_predict": max_tokens,
                    },
                },
            )
            eval_count = int(payload.get("eval_count") or 0)
            eval_duration = int(payload.get("eval_duration") or 0)
            tokens_per_second = (
                round(eval_count / (eval_duration / 1_000_000_000), 2)
                if eval_count and eval_duration
                else None
            )
            OLLAMA_GENERATION_DURATION.labels(switched["model"]).observe(
                eval_duration / 1_000_000_000
            )
            OLLAMA_TOKENS.labels(switched["model"], "prompt").inc(
                int(payload.get("prompt_eval_count") or 0)
            )
            OLLAMA_TOKENS.labels(switched["model"], "output").inc(eval_count)
            if tokens_per_second is not None:
                OLLAMA_TOKENS_PER_SECOND.labels(switched["model"]).set(tokens_per_second)
            message = payload.get("message") or {}
            return {
                "tier": tier,
                "model": switched["model"],
                "answer": str(message.get("content") or ""),
                "thinking": message.get("thinking") or payload.get("thinking"),
                "load_duration_ms": round(int(payload.get("load_duration") or 0) / 1_000_000, 2),
                "generation_duration_ms": round(eval_duration / 1_000_000, 2),
                "prompt_tokens": int(payload.get("prompt_eval_count") or 0),
                "output_tokens": eval_count,
                "tokens_per_second": tokens_per_second,
                "unloaded_after": unload_after,
            }
