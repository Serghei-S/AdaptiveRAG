from httpx import ASGITransport, AsyncClient

from app.core.config import Settings
from app.main import app
from app.services.ollama import resolve_model, runtime_model
from app.services.rag import ResearchPipeline


async def test_liveness() -> None:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/v1/health/live")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


async def test_research_contract(monkeypatch) -> None:
    async def fake_run(self, payload):
        return {
            "request_id": "12345678-1234-5678-1234-567812345678",
            "status": "completed",
            "question": payload.question,
            "answer": "A grounded answer [S1].",
            "sources": [
                {
                    "citation": "S1",
                    "arxiv_id": "2401.00001",
                    "title": "A paper",
                    "url": "https://arxiv.org/abs/2401.00001",
                }
            ],
            "evidence": [
                {
                    "citation": "S1",
                    "chunk_id": "2401.00001:p1:c0",
                    "arxiv_id": "2401.00001",
                    "page": 1,
                    "section": "Abstract",
                    "text": "Evidence.",
                    "score": 0.8,
                }
            ],
            "routing": {"provider": "ollama", "model": "test", "reason": "test"},
            "message": "Citations validated.",
            "citation_coverage": 1,
            "duration_ms": 1,
        }

    monkeypatch.setattr(ResearchPipeline, "run", fake_run)
    async with app.router.lifespan_context(app):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post(
                "/api/v1/research",
                json={
                    "question": "Сравни современные подходы к RAG",
                    "max_papers": 8,
                    "allow_cloud": False,
                    "model_tier": "auto",
                },
            )

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "completed"
    assert payload["answer"].endswith("[S1].")
    assert payload["routing"]["provider"] == "ollama"


def test_model_tiers_have_explicit_quantized_tags() -> None:
    settings = Settings()

    assert resolve_model(settings, "base") == "qwen3.5:4b-q4_K_M"
    assert resolve_model(settings, "large") == "qwen3.5:9b-q4_K_M"


def test_runtime_model_reports_hybrid_offload() -> None:
    payload = runtime_model(
        {
            "name": "qwen3.5:9b-q4_K_M",
            "size": 8_000,
            "size_vram": 3_000,
            "context_length": 4_096,
        }
    )

    assert payload["vram_percent"] == 37.5
    assert payload["processor"] == "62.5% CPU / 37.5% GPU"
