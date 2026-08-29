from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator


class ResearchRequest(BaseModel):
    question: str = Field(min_length=3, max_length=2_000)
    max_papers: int = Field(default=8, ge=1, le=25)
    published_from: date | None = None
    published_to: date | None = None
    allow_cloud: bool = False

    @model_validator(mode="after")
    def validate_date_range(self) -> "ResearchRequest":
        if (
            self.published_from is not None
            and self.published_to is not None
            and self.published_from > self.published_to
        ):
            raise ValueError("published_from must not be later than published_to")
        return self


class SourceReference(BaseModel):
    arxiv_id: str
    title: str
    url: str


class EvidenceReference(BaseModel):
    chunk_id: str
    arxiv_id: str
    page: int | None = None
    section: str | None = None
    text: str


class RoutingDecision(BaseModel):
    provider: Literal["ollama", "cloud"] | None
    model: str | None
    reason: str


class ResearchResponse(BaseModel):
    request_id: UUID
    status: Literal["scaffold", "processing", "completed", "failed"]
    question: str
    answer: str | None
    sources: list[SourceReference]
    evidence: list[EvidenceReference]
    routing: RoutingDecision
    message: str

