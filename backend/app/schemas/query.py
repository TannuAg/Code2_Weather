from pydantic import BaseModel

from app.schemas.intent import ExtractedIntent


class QueryRequest(BaseModel):
    question: str


class QueryResponse(BaseModel):
    answer: str
    intent: ExtractedIntent
    weather_snapshot: dict
    stale: bool
    warnings: list[str] = []
