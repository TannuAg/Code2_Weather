import logging
from datetime import datetime, time, timedelta

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.config import settings
from app.db.models import QueryHistory, User
from app.db.session import get_db
from app.errors import AppError
from app.llm.answering import generate_answer
from app.llm.intent_extraction import extract_intent
from app.schemas.intent import ExtractedIntent
from app.schemas.query import QueryRequest, QueryResponse
from app.schemas.weather import WeatherResult
from app.weather import service as weather_service

logger = logging.getLogger("app.routers.query")

router = APIRouter(prefix="/api", tags=["query"])

# Used when a question has a day but no specific hour (e.g. "tomorrow"),
# so we have a single hour to look up in the hourly forecast cache/API.
DEFAULT_HOUR_FOR_DAY_LEVEL_QUESTIONS = 12


async def _save_history(
    db: AsyncSession,
    user_id,
    raw_query: str,
    intent: ExtractedIntent | None,
    result: WeatherResult | None,
    final_answer: str | None,
    error_code: str | None,
) -> None:
    """Persist every /api/query attempt, success or failure (FR11) -- whatever
    stage was reached is recorded, with later fields left null."""
    db.add(
        QueryHistory(
            user_id=user_id,
            raw_query=raw_query,
            extracted_intent=intent.model_dump() if intent else None,
            weather_snapshot=result.data if result else None,
            final_answer=final_answer,
            error_code=error_code,
            is_stale=result.stale if result else False,
        )
    )
    await db.commit()


@router.post("/query", response_model=QueryResponse)
async def query(
    payload: QueryRequest, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> QueryResponse:
    question = payload.question.strip()
    intent: ExtractedIntent | None = None
    result: WeatherResult | None = None

    try:
        if not question:
            raise AppError("EMPTY_QUESTION", "Question must not be empty.", status_code=400)

        intent = await extract_intent(question)
        location = await weather_service.resolve_location(intent.location)

        warnings: list[str] = []
        if intent.assumed_default_time:
            warnings.append("No time was specified in your question -- assumed you meant right now.")

        if intent.relative_day_offset == 0 and intent.hour is None:
            result = await weather_service.get_current_weather(location.lat, location.lon)
        else:
            hour = intent.hour
            if hour is None:
                hour = DEFAULT_HOUR_FOR_DAY_LEVEL_QUESTIONS
                warnings.append(
                    "No specific hour was given -- used midday (12:00) as a representative time for that day."
                )

            target_dt = datetime.combine(
                datetime.now().date() + timedelta(days=intent.relative_day_offset), time(hour=hour)
            )
            result = await weather_service.get_hour_weather(location.lat, location.lon, target_dt)
            if result is None:
                raise AppError(
                    "OUT_OF_FORECAST_RANGE",
                    f"Weather data isn't available that far ahead (forecast covers up to "
                    f"{settings.weather_forecast_days} days).",
                    status_code=422,
                )

        if result.stale:
            warnings.append(f"Weather data may be out of date (last refreshed {result.stale_as_of}).")

        answer = await generate_answer(question, result.data)

    except AppError as exc:
        await _save_history(db, user.id, question, intent, result, final_answer=None, error_code=exc.code)
        raise

    await _save_history(db, user.id, question, intent, result, final_answer=answer, error_code=None)

    return QueryResponse(
        answer=answer,
        intent=intent,
        weather_snapshot=result.data,
        stale=result.stale,
        warnings=warnings,
    )
