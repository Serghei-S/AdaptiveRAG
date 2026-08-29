import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from time import perf_counter

import httpx
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from prometheus_client import make_asgi_app
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from app.api.router import api_router
from app.core.config import get_settings
from app.observability.metrics import HTTP_DURATION, HTTP_REQUESTS


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    app.state.http_client = httpx.AsyncClient(
        timeout=httpx.Timeout(settings.external_request_timeout_seconds)
    )
    app.state.model_switch_lock = asyncio.Lock()
    app.state.research_lock = asyncio.Lock()
    app.state.db_engine = create_async_engine(settings.database_url, pool_pre_ping=True)

    yield

    await app.state.http_client.aclose()
    engine: AsyncEngine = app.state.db_engine
    await engine.dispose()


def create_app() -> FastAPI:
    settings = get_settings()
    application = FastAPI(
        title=settings.app_name,
        version="0.2.0",
        description="Local-first research assistant for arXiv papers.",
        lifespan=lifespan,
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    application.mount("/metrics", make_asgi_app())
    application.include_router(api_router, prefix=settings.api_v1_prefix)

    @application.middleware("http")
    async def prometheus_middleware(request: Request, call_next):
        if request.url.path == "/metrics":
            return await call_next(request)

        started_at = perf_counter()
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
            return response
        finally:
            route = request.scope.get("route")
            route_path = getattr(route, "path", "unmatched")
            elapsed = perf_counter() - started_at
            HTTP_REQUESTS.labels(request.method, route_path, str(status_code)).inc()
            HTTP_DURATION.labels(request.method, route_path).observe(elapsed)

    @application.get("/", tags=["service"])
    async def service_info() -> dict[str, str]:
        return {
            "name": settings.app_name,
            "version": "0.2.0",
            "docs": "/docs",
        }

    return application


app = create_app()
