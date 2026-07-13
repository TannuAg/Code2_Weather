from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class HistoryItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    raw_query: str
    extracted_intent: dict | None
    weather_snapshot: dict | None
    final_answer: str | None
    error_code: str | None
    is_stale: bool
    created_at: datetime


class HistoryResponse(BaseModel):
    items: list[HistoryItem]
    total: int
