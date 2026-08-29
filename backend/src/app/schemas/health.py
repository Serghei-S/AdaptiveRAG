from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class DependencyStatus(BaseModel):
    status: Literal["up", "down"]
    latency_ms: float
    detail: str | None = None


class LivenessResponse(BaseModel):
    status: Literal["ok"]
    timestamp: datetime


class ReadinessResponse(BaseModel):
    status: Literal["ready", "degraded"]
    timestamp: datetime
    dependencies: dict[str, DependencyStatus]

