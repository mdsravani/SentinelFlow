from datetime import datetime, timezone
from uuid import uuid4

from pydantic import BaseModel, Field


class TelemetryEvent(BaseModel):
    event_id: str = Field(default_factory=lambda: str(uuid4()), min_length=8, max_length=64)
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    service: str = Field(min_length=1, max_length=64)
    endpoint: str = Field(min_length=1, max_length=128)
    status_code: int = Field(ge=100, le=599)
    latency_ms: float = Field(ge=0, le=120_000)
    error_message: str | None = Field(default=None, max_length=1000)
