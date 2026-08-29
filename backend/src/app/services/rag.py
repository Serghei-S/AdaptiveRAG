from __future__ import annotations

import re
from time import perf_counter
from typing import Any, Literal
from uuid import uuid4

import httpx

from app.core.config import Settings
from app.observability.metrics import (
    CITATION_COVERAGE,
    RAG_STAGE_DURATION,
    RESEARCH_REQUESTS,
    RETRIEVED_CHUNKS,
)
from app.schemas.models import ModelTier
from app.schemas.research import ResearchRequest
from app.services.corpus import CorpusStore
from app.services.ollama import OllamaModelError, OllamaModelManager

CITATION_PATTERN = re.compile(r"\[S(\d+)\]")
COMPLEXITY_MARKERS = (
    "сравни",
    "сопостав",
    "обзор",
    "проанализ",
    "тенденц",
    "compare",
    "survey",
    "analy",
    "trade-off",
)


class ResearchError(RuntimeError):
    pass


def choose_model_tier(
    question: str,
    requested: Literal["auto", "base", "large"],
    context_chars: int,
) -> ModelTier:
    if requested != "auto":
        return requested
    normalized = question.casefold()
    complex_query = any(marker in normalized for marker in COMPLEXITY_MARKERS)
    return "large" if complex_query or context_chars > 7_500 else "base"


def build_context(
    chunks: list[dict[str, Any]], max_chars: int
) -> tuple[str, list[dict[str, Any]]]:
    citations: dict[str, str] = {}
    blocks: list[str] = []
    used: list[dict[str, Any]] = []
    current_size = 0

    for chunk in chunks:
        arxiv_id = str(chunk["arxiv_id"])
        citation = citations.setdefault(arxiv_id, f"S{len(citations) + 1}")
        heading = (
            f"[{citation}] {chunk.get('title', 'Untitled')} | arXiv:{arxiv_id} | "
            f"page {chunk.get('page') or '?'} | section {chunk.get('section') or 'Unknown'}\n"
        )
        remaining = max_chars - current_size - len(heading) - 2
        if remaining < 300:
            break
        text = str(chunk["text"]).strip()[:remaining]
        block = f"{heading}{text}"
        blocks.append(block)
        used.append({**chunk, "citation": citation, "text": text})
        current_size += len(block) + 2

    return "\n\n".join(blocks), used


def cited_source_numbers(answer: str) -> set[int]:
    return {int(match) for match in CITATION_PATTERN.findall(answer)}


def citation_coverage(answer: str, source_count: int) -> tuple[float, set[int]]:
    citations = cited_source_numbers(answer)
    valid = {number for number in citations if 1 <= number <= source_count}
    coverage = len(valid) / source_count if source_count else 0.0
    return round(coverage, 3), citations - valid


class ResearchPipeline:
    def __init__(
        self,
        *,
        client: httpx.AsyncClient,
        settings: Settings,
        model_manager: OllamaModelManager,
        corpus: CorpusStore,
    ) -> None:
        self.client = client
        self.settings = settings
        self.model_manager = model_manager
        self.corpus = corpus

    async def run(self, payload: ResearchRequest) -> dict[str, Any]:
        started_at = perf_counter()
        tier: ModelTier = "base"
        try:
            chunks = await self.corpus.retrieve(
                payload.question,
                max_papers=payload.max_papers,
                published_from=payload.published_from,
                published_to=payload.published_to,
            )
            RETRIEVED_CHUNKS.observe(len(chunks))
            if not chunks:
                raise ResearchError(
                    "No relevant evidence was found in the indexed corpus for this question."
                )

            context, evidence = build_context(chunks, self.settings.rag_context_max_chars)
            if not evidence:
                raise ResearchError("The retrieved evidence did not fit into the context window.")
            tier = choose_model_tier(payload.question, payload.model_tier, len(context))
            system = (
                "You are a scientific research assistant. Answer in the same language as "
                "the question. Use only the supplied evidence. Never invent papers, results, "
                "numbers, or citations. Cite every factual paragraph with one or more exact "
                "source markers such as [S1]. If the evidence is insufficient, state that "
                "limitation explicitly. Keep the answer structured and concise."
            )
            prompt = (
                f"Research question:\n{payload.question}\n\n"
                f"Evidence from the local arXiv corpus:\n{context}\n\n"
                "Write a grounded synthesis. Preserve the [S#] citation syntax exactly."
            )

            provider = "ollama"
            model = self.settings.ollama_base_model
            try:
                with RAG_STAGE_DURATION.labels("generation").time():
                    generated = await self.model_manager.chat(
                        tier=tier,
                        prompt=prompt,
                        system=system,
                        max_tokens=self.settings.rag_max_output_tokens,
                        think=False,
                        unload_after=True,
                    )
                answer = generated["answer"].strip()
                model = generated["model"]
            except OllamaModelError as exc:
                if not self._cloud_allowed(payload):
                    raise ResearchError(str(exc)) from exc
                provider = "cloud"
                model = self.settings.cloud_llm_model
                with RAG_STAGE_DURATION.labels("cloud_generation").time():
                    answer = await self._cloud_chat(system, prompt)

            sources = _source_references(evidence)
            coverage, invalid = citation_coverage(answer, len(sources))
            CITATION_COVERAGE.set(coverage)
            if not cited_source_numbers(answer):
                message = "Answer generated, but citation validation found no source markers."
            elif invalid:
                invalid_text = ", ".join(f"S{number}" for number in sorted(invalid))
                message = f"Answer generated with invalid citation markers: {invalid_text}."
            else:
                message = "Answer generated from the indexed local corpus; citations validated."

            RESEARCH_REQUESTS.labels("completed", tier).inc()
            return {
                "request_id": uuid4(),
                "status": "completed",
                "question": payload.question,
                "answer": answer,
                "sources": sources,
                "evidence": [
                    {
                        "citation": item["citation"],
                        "chunk_id": item["chunk_id"],
                        "arxiv_id": item["arxiv_id"],
                        "page": item.get("page"),
                        "section": item.get("section"),
                        "text": item["text"],
                        "score": round(float(item["score"]), 4),
                    }
                    for item in evidence
                ],
                "routing": {
                    "provider": provider,
                    "model": model,
                    "reason": _routing_reason(payload.model_tier, tier, provider),
                },
                "message": message,
                "citation_coverage": coverage,
                "duration_ms": round((perf_counter() - started_at) * 1_000, 2),
            }
        except Exception:
            RESEARCH_REQUESTS.labels("failed", tier).inc()
            raise

    def _cloud_allowed(self, payload: ResearchRequest) -> bool:
        return all(
            (
                payload.allow_cloud,
                self.settings.cloud_fallback_enabled,
                self.settings.cloud_llm_base_url,
                self.settings.cloud_llm_api_key,
                self.settings.cloud_llm_model,
            )
        )

    async def _cloud_chat(self, system: str, prompt: str) -> str:
        url = f"{self.settings.cloud_llm_base_url.rstrip('/')}/chat/completions"
        try:
            response = await self.client.post(
                url,
                headers={"Authorization": f"Bearer {self.settings.cloud_llm_api_key}"},
                json={
                    "model": self.settings.cloud_llm_model,
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": prompt},
                    ],
                    "temperature": 0.1,
                    "max_tokens": self.settings.rag_max_output_tokens,
                },
                timeout=httpx.Timeout(self.settings.ollama_load_timeout_seconds),
            )
            response.raise_for_status()
            result = response.json()
            return str(result["choices"][0]["message"]["content"]).strip()
        except (httpx.HTTPError, KeyError, IndexError, ValueError) as exc:
            raise ResearchError(f"Cloud fallback failed: {exc}") from exc


def _source_references(evidence: list[dict[str, Any]]) -> list[dict[str, Any]]:
    sources: dict[str, dict[str, Any]] = {}
    for item in evidence:
        arxiv_id = str(item["arxiv_id"])
        sources.setdefault(
            arxiv_id,
            {
                "citation": item["citation"],
                "arxiv_id": arxiv_id,
                "title": item.get("title") or "Untitled",
                "url": item.get("source_url") or f"https://arxiv.org/abs/{arxiv_id}",
                "pdf_url": item.get("pdf_url"),
            },
        )
    return list(sources.values())


def _routing_reason(
    requested: Literal["auto", "base", "large"],
    selected: ModelTier,
    provider: str,
) -> str:
    if provider == "cloud":
        return "The selected local model failed, so the configured cloud fallback was used."
    if requested != "auto":
        return f"The user explicitly selected the {selected} local tier."
    if selected == "large":
        return "The adaptive router selected the larger local model for an analytical query."
    return "The adaptive router selected the base local model for a focused query."
