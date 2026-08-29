from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

ModelTier = Literal["base", "large"]


class ModelRole(BaseModel):
    tier: ModelTier
    name: str
    installed: bool
    active: bool


class RuntimeModel(BaseModel):
    name: str
    size_bytes: int
    size_vram_bytes: int
    vram_percent: float
    processor: str
    context_length: int | None = None
    expires_at: datetime | None = None


class ModelCatalogResponse(BaseModel):
    roles: list[ModelRole]
    running: list[RuntimeModel]
    policy: str


class ModelSwitchRequest(BaseModel):
    tier: ModelTier


class ModelSwitchResponse(BaseModel):
    tier: ModelTier
    model: str
    unloaded: list[str]
    runtime: RuntimeModel


class ModelChatRequest(BaseModel):
    tier: ModelTier = "base"
    prompt: str = Field(min_length=1, max_length=8_000)
    system: str | None = Field(default=None, max_length=4_000)
    max_tokens: int = Field(default=256, ge=1, le=1_024)
    think: bool = False
    unload_after: bool = False


class ModelChatResponse(BaseModel):
    tier: ModelTier
    model: str
    answer: str
    thinking: str | None = None
    load_duration_ms: float
    generation_duration_ms: float
    prompt_tokens: int
    output_tokens: int
    tokens_per_second: float | None = None
    unloaded_after: bool
