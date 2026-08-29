from fastapi import APIRouter, HTTPException, Request, status

from app.core.config import get_settings
from app.schemas.models import (
    ModelCatalogResponse,
    ModelChatRequest,
    ModelChatResponse,
    ModelSwitchRequest,
    ModelSwitchResponse,
)
from app.services.ollama import OllamaModelError, OllamaModelManager

router = APIRouter()


def manager(request: Request) -> OllamaModelManager:
    return OllamaModelManager(
        client=request.app.state.http_client,
        settings=get_settings(),
        lock=request.app.state.model_switch_lock,
    )


def unavailable(exc: OllamaModelError) -> HTTPException:
    return HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))


@router.get("", response_model=ModelCatalogResponse)
async def get_models(request: Request) -> ModelCatalogResponse:
    try:
        return ModelCatalogResponse.model_validate(await manager(request).catalog())
    except OllamaModelError as exc:
        raise unavailable(exc) from exc


@router.post("/switch", response_model=ModelSwitchResponse)
async def switch_model(payload: ModelSwitchRequest, request: Request) -> ModelSwitchResponse:
    try:
        return ModelSwitchResponse.model_validate(await manager(request).switch(payload.tier))
    except OllamaModelError as exc:
        raise unavailable(exc) from exc


@router.post("/chat", response_model=ModelChatResponse)
async def chat(payload: ModelChatRequest, request: Request) -> ModelChatResponse:
    try:
        result = await manager(request).chat(
            tier=payload.tier,
            prompt=payload.prompt,
            system=payload.system,
            max_tokens=payload.max_tokens,
            think=payload.think,
            unload_after=payload.unload_after,
        )
        return ModelChatResponse.model_validate(result)
    except OllamaModelError as exc:
        raise unavailable(exc) from exc
