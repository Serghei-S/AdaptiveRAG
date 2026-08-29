from typing import Literal

from pydantic import BaseModel


class CorpusStatus(BaseModel):
    status: Literal["not_indexed", "partial", "ready", "unavailable"]
    dataset_available: bool
    dataset_chunks: int
    indexed_chunks: int
    collection: str
    embedding_model: str
    embedding_dimensions: int
    message: str


class CorpusIndexRequest(BaseModel):
    recreate: bool = False


class CorpusIndexResponse(CorpusStatus):
    indexed_now: int
    duration_ms: float
