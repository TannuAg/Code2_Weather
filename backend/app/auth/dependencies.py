from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.security import decode_access_token
from app.db.models import User
from app.db.session import get_db
from app.errors import AppError

_bearer_scheme = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    if credentials is None:
        raise AppError("NOT_AUTHENTICATED", "Missing bearer token", status_code=401)

    user_id = decode_access_token(credentials.credentials)
    if user_id is None:
        raise AppError("INVALID_TOKEN", "Invalid or expired token", status_code=401)

    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user is None:
        raise AppError("INVALID_TOKEN", "User for this token no longer exists", status_code=401)

    return user
