from fastapi import APIRouter, HTTPException, Request, status

from app.core.config import get_settings
from app.schemas.research import ResearchRequest, ResearchResponse
from app.services.corpus import CorpusError, CorpusStore
from app.services.ollama import OllamaModelManager
from app.services.rag import ResearchError, ResearchPipeline

router = APIRouter()


@router.post("", response_model=ResearchResponse)
async def create_research_request(
    payload: ResearchRequest, request: Request
) -> ResearchResponse:
    settings = get_settings()
    manager = OllamaModelManager(
        client=request.app.state.http_client,
        settings=settings,
        lock=request.app.state.model_switch_lock,
    )
    corpus = CorpusStore(
        client=request.app.state.http_client,
        settings=settings,
        model_manager=manager,
    )
    pipeline = ResearchPipeline(
        client=request.app.state.http_client,
        settings=settings,
        model_manager=manager,
        corpus=corpus,
    )
    try:
        async with request.app.state.research_lock:
            return ResearchResponse.model_validate(await pipeline.run(payload))
    except CorpusError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except ResearchError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
        ) from exc
