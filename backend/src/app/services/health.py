from time import perf_counter

import httpx
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.schemas.health import DependencyStatus


async def check_postgres(engine: AsyncEngine) -> DependencyStatus:
    started_at = perf_counter()
    try:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
        return DependencyStatus(
            status="up",
            latency_ms=_elapsed_ms(started_at),
        )
    except Exception as exc:
        return DependencyStatus(
            status="down",
            latency_ms=_elapsed_ms(started_at),
            detail=_safe_error(exc),
        )


async def check_http_dependency(
    client: httpx.AsyncClient,
    name: str,
    url: str,
) -> DependencyStatus:
    started_at = perf_counter()
    try:
        response = await client.get(url)
        response.raise_for_status()
        return DependencyStatus(
            status="up",
            latency_ms=_elapsed_ms(started_at),
        )
    except Exception as exc:
        return DependencyStatus(
            status="down",
            latency_ms=_elapsed_ms(started_at),
            detail=f"{name}: {_safe_error(exc)}",
        )


def _elapsed_ms(started_at: float) -> float:
    return round((perf_counter() - started_at) * 1_000, 2)


def _safe_error(exc: Exception) -> str:
    return f"{type(exc).__name__}: {exc}"[:300]

