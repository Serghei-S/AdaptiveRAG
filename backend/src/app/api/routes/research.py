from uuid import uuid4

from fastapi import APIRouter, status

from app.schemas.research import ResearchRequest, ResearchResponse, RoutingDecision

router = APIRouter()


@router.post("", response_model=ResearchResponse, status_code=status.HTTP_202_ACCEPTED)
async def create_research_request(payload: ResearchRequest) -> ResearchResponse:
    """Reserve the public contract while the research pipeline is implemented."""
    return ResearchResponse(
        request_id=uuid4(),
        status="scaffold",
        question=payload.question,
        answer=None,
        sources=[],
        evidence=[],
        routing=RoutingDecision(
            provider=None,
            model=None,
            reason="The model router will run after retrieval is implemented.",
        ),
        message=(
            "Request contract is active. arXiv search, retrieval and generation "
            "will be implemented in the next iteration."
        ),
    )

