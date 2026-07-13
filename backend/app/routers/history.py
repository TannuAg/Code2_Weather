from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.db.models import QueryHistory, User
from app.db.session import get_db
from app.schemas.history import HistoryItem, HistoryResponse

router = APIRouter(prefix="/api", tags=["history"])


@router.get("/history", response_model=HistoryResponse)
async def get_history(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> HistoryResponse:
    total = await db.scalar(
        select(func.count()).select_from(QueryHistory).where(QueryHistory.user_id == user.id)
    )

    result = await db.execute(
        select(QueryHistory)
        .where(QueryHistory.user_id == user.id)
        .order_by(QueryHistory.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    items = result.scalars().all()

    return HistoryResponse(items=[HistoryItem.model_validate(item) for item in items], total=total or 0)
