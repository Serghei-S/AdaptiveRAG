from fastapi import APIRouter

from app.api.routes import health, models, research

api_router = APIRouter()
api_router.include_router(health.router, prefix="/health", tags=["health"])
api_router.include_router(models.router, prefix="/models", tags=["models"])
api_router.include_router(research.router, prefix="/research", tags=["research"])
