from httpx import ASGITransport, AsyncClient

from app.core.config import Settings
from app.main import app
from app.services.ollama import resolve_model, runtime_model


async def test_liveness() -> None:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/v1/health/live")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


async def test_research_contract() -> None:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/api/v1/research",
            json={
                "question": "Сравни современные подходы к RAG",
                "max_papers": 8,
                "allow_cloud": False,
            },
        )

    assert response.status_code == 202
    payload = response.json()
    assert payload["status"] == "scaffold"
    assert payload["answer"] is None
    assert payload["routing"]["provider"] is None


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
