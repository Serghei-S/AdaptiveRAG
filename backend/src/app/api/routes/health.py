import asyncio
from datetime import UTC, datetime

from fastapi import APIRouter, Request

from app.core.config import get_settings
from app.observability.metrics import DEPENDENCY_UP
from app.schemas.health import DependencyStatus, LivenessResponse, ReadinessResponse
from app.services.health import check_http_dependency, check_postgres

router = APIRouter()


@router.get("/live", response_model=LivenessResponse)
async def liveness() -> LivenessResponse:
    return LivenessResponse(status="ok", timestamp=datetime.now(UTC))


@router.get("/ready", response_model=ReadinessResponse)
async def readiness(request: Request) -> ReadinessResponse:
    settings = get_settings()
    postgres, qdrant, ollama = await asyncio.gather(
        check_postgres(request.app.state.db_engine),
        check_http_dependency(
            client=request.app.state.http_client,
            name="qdrant",
            url=f"{settings.qdrant_url.rstrip('/')}/collections",
        ),
        check_http_dependency(
            client=request.app.state.http_client,
            name="ollama",
            url=f"{settings.ollama_base_url.rstrip('/')}/api/version",
        ),
    )
    dependencies: dict[str, DependencyStatus] = {
        "postgres": postgres,
        "qdrant": qdrant,
        "ollama": ollama,
    }
    for name, dependency in dependencies.items():
        DEPENDENCY_UP.labels(name).set(1 if dependency.status == "up" else 0)
    is_ready = all(item.status == "up" for item in dependencies.values())
    return ReadinessResponse(
        status="ready" if is_ready else "degraded",
        timestamp=datetime.now(UTC),
        dependencies=dependencies,
    )
