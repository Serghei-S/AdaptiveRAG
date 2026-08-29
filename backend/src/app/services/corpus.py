from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from time import perf_counter
from typing import Any
from uuid import NAMESPACE_URL, uuid5

import httpx

from app.core.config import Settings
from app.observability.metrics import INDEXED_CHUNKS, RAG_STAGE_DURATION
from app.services.ollama import OllamaModelManager


class CorpusError(RuntimeError):
    pass


def point_id_for_chunk(chunk_id: str) -> str:
    return str(uuid5(NAMESPACE_URL, f"adaptive-rag:{chunk_id}"))


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        raise CorpusError(f"Dataset not found: {path}")
    records: list[dict[str, Any]] = []
    try:
        with path.open(encoding="utf-8") as stream:
            for line_number, line in enumerate(stream, start=1):
                if line.strip():
                    record = json.loads(line)
                    if not record.get("chunk_id") or not record.get("text"):
                        raise CorpusError(f"Invalid dataset record at line {line_number}")
                    records.append(record)
    except (OSError, json.JSONDecodeError) as exc:
        raise CorpusError(f"Cannot read dataset {path}: {exc}") from exc
    return records


class CorpusStore:
    def __init__(
        self,
        *,
        client: httpx.AsyncClient,
        settings: Settings,
        model_manager: OllamaModelManager,
    ) -> None:
        self.client = client
        self.settings = settings
        self.model_manager = model_manager
        self.base_url = settings.qdrant_url.rstrip("/")
        self.collection = settings.qdrant_collection
        self.timeout = httpx.Timeout(settings.ollama_load_timeout_seconds)

    async def _qdrant(
        self,
        method: str,
        path: str,
        *,
        json_body: dict[str, Any] | None = None,
        allow_not_found: bool = False,
    ) -> dict[str, Any] | None:
        try:
            response = await self.client.request(
                method,
                f"{self.base_url}{path}",
                json=json_body,
                timeout=self.timeout,
            )
            if allow_not_found and response.status_code == 404:
                return None
            response.raise_for_status()
            return response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise CorpusError(f"Qdrant request failed for {path}: {exc}") from exc

    async def collection_info(self) -> dict[str, Any] | None:
        return await self._qdrant(
            "GET", f"/collections/{self.collection}", allow_not_found=True
        )

    async def status(self) -> dict[str, Any]:
        path = self.settings.sample_dataset_path
        if not path.is_file():
            return {
                "status": "unavailable",
                "dataset_available": False,
                "dataset_chunks": 0,
                "indexed_chunks": 0,
                "collection": self.collection,
                "embedding_model": self.settings.ollama_embedding_model,
                "embedding_dimensions": self.settings.ollama_embedding_dimensions,
                "message": f"Dataset not found at {path}",
            }

        dataset_chunks = len(read_jsonl(path))
        info = await self.collection_info()
        indexed_chunks = int((info or {}).get("result", {}).get("points_count") or 0)
        INDEXED_CHUNKS.set(indexed_chunks)
        if indexed_chunks == dataset_chunks and indexed_chunks > 0:
            state = "ready"
            message = "Corpus is indexed and ready for research."
        elif indexed_chunks > 0:
            state = "partial"
            message = "Corpus index is incomplete; run indexing again."
        else:
            state = "not_indexed"
            message = "Dataset is available but has not been indexed."
        return {
            "status": state,
            "dataset_available": True,
            "dataset_chunks": dataset_chunks,
            "indexed_chunks": indexed_chunks,
            "collection": self.collection,
            "embedding_model": self.settings.ollama_embedding_model,
            "embedding_dimensions": self.settings.ollama_embedding_dimensions,
            "message": message,
        }

    async def _create_collection(self) -> None:
        await self._qdrant(
            "PUT",
            f"/collections/{self.collection}",
            json_body={
                "vectors": {
                    "size": self.settings.ollama_embedding_dimensions,
                    "distance": "Cosine",
                }
            },
        )

    async def _ensure_collection(self, recreate: bool) -> None:
        info = await self.collection_info()
        if recreate and info is not None:
            await self._qdrant("DELETE", f"/collections/{self.collection}")
            info = None
        if info is None:
            await self._create_collection()
            return

        vectors = info.get("result", {}).get("config", {}).get("params", {}).get("vectors", {})
        actual_size = vectors.get("size") if isinstance(vectors, dict) else None
        if actual_size != self.settings.ollama_embedding_dimensions:
            raise CorpusError(
                "Qdrant collection uses a different vector size. "
                "Reindex it with recreate=true."
            )

    async def index(self, *, recreate: bool) -> dict[str, Any]:
        started_at = perf_counter()
        chunks = read_jsonl(self.settings.sample_dataset_path)
        await self._ensure_collection(recreate)

        batch_size = self.settings.ollama_embedding_batch_size
        indexed_now = 0
        with RAG_STAGE_DURATION.labels("index").time():
            for start in range(0, len(chunks), batch_size):
                batch = chunks[start : start + batch_size]
                embeddings = await self.model_manager.embed(
                    [str(chunk["text"]) for chunk in batch],
                    unload_after=start + batch_size >= len(chunks),
                )
                points = [
                    {
                        "id": point_id_for_chunk(str(chunk["chunk_id"])),
                        "vector": vector,
                        "payload": chunk,
                    }
                    for chunk, vector in zip(batch, embeddings, strict=True)
                ]
                await self._qdrant(
                    "PUT",
                    f"/collections/{self.collection}/points?wait=true",
                    json_body={"points": points},
                )
                indexed_now += len(points)
                INDEXED_CHUNKS.set(indexed_now)

        current = await self.status()
        return {
            **current,
            "indexed_now": indexed_now,
            "duration_ms": round((perf_counter() - started_at) * 1_000, 2),
        }

    async def retrieve(
        self,
        question: str,
        *,
        max_papers: int,
        published_from: date | None,
        published_to: date | None,
    ) -> list[dict[str, Any]]:
        status = await self.status()
        if status["status"] != "ready":
            raise CorpusError(status["message"])

        instruction = (
            "Instruct: Retrieve scientific passages that directly answer the research "
            f"question.\nQuery: {question}"
        )
        with RAG_STAGE_DURATION.labels("embed_query").time():
            query_vector = (await self.model_manager.embed([instruction], unload_after=True))[0]

        limit = max(self.settings.retrieval_top_k * 5, 30)
        body: dict[str, Any] = {
            "query": query_vector,
            "limit": limit,
            "with_payload": True,
            "with_vector": False,
        }
        if self.settings.retrieval_score_threshold > -1:
            body["score_threshold"] = self.settings.retrieval_score_threshold

        with RAG_STAGE_DURATION.labels("vector_search").time():
            response = await self._qdrant(
                "POST", f"/collections/{self.collection}/points/query", json_body=body
            )
        candidates = (response or {}).get("result", {}).get("points", [])
        selected: list[dict[str, Any]] = []
        per_paper: dict[str, int] = {}
        for candidate in candidates:
            payload = candidate.get("payload") or {}
            arxiv_id = str(payload.get("arxiv_id") or "")
            if not arxiv_id or not _date_matches(
                payload.get("published_at"), published_from, published_to
            ):
                continue
            if arxiv_id not in per_paper and len(per_paper) >= max_papers:
                continue
            if per_paper.get(arxiv_id, 0) >= 2:
                continue
            selected.append({**payload, "score": float(candidate.get("score") or 0)})
            per_paper[arxiv_id] = per_paper.get(arxiv_id, 0) + 1
            if len(selected) >= self.settings.retrieval_top_k:
                break
        return selected


def _date_matches(value: object, lower: date | None, upper: date | None) -> bool:
    if lower is None and upper is None:
        return True
    try:
        published = date.fromisoformat(str(value)[:10])
    except ValueError:
        return False
    return not ((lower and published < lower) or (upper and published > upper))
