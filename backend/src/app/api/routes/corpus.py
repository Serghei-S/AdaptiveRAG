from fastapi import APIRouter, HTTPException, Request, status

from app.core.config import get_settings
from app.schemas.corpus import CorpusIndexRequest, CorpusIndexResponse, CorpusStatus
from app.services.corpus import CorpusError, CorpusStore
from app.services.ollama import OllamaModelError, OllamaModelManager

router = APIRouter()


def store(request: Request) -> CorpusStore:
    settings = get_settings()
    manager = OllamaModelManager(
        client=request.app.state.http_client,
        settings=settings,
        lock=request.app.state.model_switch_lock,
    )
    return CorpusStore(
        client=request.app.state.http_client,
        settings=settings,
        model_manager=manager,
    )


@router.get("/status", response_model=CorpusStatus)
async def corpus_status(request: Request) -> CorpusStatus:
    try:
        return CorpusStatus.model_validate(await store(request).status())
    except CorpusError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
        ) from exc


@router.post("/index", response_model=CorpusIndexResponse)
async def index_corpus(payload: CorpusIndexRequest, request: Request) -> CorpusIndexResponse:
    try:
        async with request.app.state.research_lock:
            result = await store(request).index(recreate=payload.recreate)
        return CorpusIndexResponse.model_validate(result)
    except (CorpusError, OllamaModelError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
        ) from exc
