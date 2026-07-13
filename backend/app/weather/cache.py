import asyncio
import json
import logging
from datetime import datetime, timezone

import redis.asyncio as redis
from redis.exceptions import RedisError

from app.config import settings

logger = logging.getLogger("app.weather.cache")

_redis: redis.Redis | None = None
_redis_loop: asyncio.AbstractEventLoop | None = None


def _get_redis() -> redis.Redis:
    # Recreated whenever the running event loop changes, so this survives
    # e.g. a test suite that exercises multiple event loops in one process --
    # under uvicorn there's exactly one loop for the app's lifetime, so this
    # never actually reconnects in production.
    global _redis, _redis_loop
    loop = asyncio.get_running_loop()
    if _redis is None or _redis_loop is not loop:
        _redis = redis.from_url(settings.redis_url, decode_responses=True)
        _redis_loop = loop
    return _redis


CURRENT_TTL_SECONDS = 30 * 60
HOURLY_TTL_SECONDS = 180 * 60
# Backup copy kept far longer than the normal TTL, read only on the
# WeatherAPI-failure fallback path (FR13) -- never returned as a "fresh" hit.
STALE_TTL_SECONDS = 24 * 60 * 60


def _current_key(lat: float, lon: float) -> str:
    return f"weather:{lat},{lon}:current"


def _hour_key(lat: float, lon: float, dt: datetime) -> str:
    return f"weather:{lat},{lon}:{dt.strftime('%Y%m%d%H')}"


def _stale_key(key: str) -> str:
    return f"{key}:stale"


async def _safe_get(key: str) -> dict | None:
    try:
        raw = await _get_redis().get(key)
    except RedisError:
        logger.warning("Redis unavailable on GET %s; degrading to direct API calls", key)
        return None
    return json.loads(raw) if raw else None


async def _safe_set(key: str, value: dict) -> None:
    try:
        payload = json.dumps(value)
        await _get_redis().set(
            key, payload, ex=CURRENT_TTL_SECONDS if key.endswith(":current") else HOURLY_TTL_SECONDS
        )
        stale_payload = json.dumps({**value, "_cached_at": datetime.now(timezone.utc).isoformat()})
        await _get_redis().set(_stale_key(key), stale_payload, ex=STALE_TTL_SECONDS)
    except RedisError:
        logger.warning("Redis unavailable on SET %s; continuing without cache", key)


async def get_current(lat: float, lon: float) -> dict | None:
    return await _safe_get(_current_key(lat, lon))


async def set_current(lat: float, lon: float, value: dict) -> None:
    await _safe_set(_current_key(lat, lon), value)


async def get_hour(lat: float, lon: float, dt: datetime) -> dict | None:
    return await _safe_get(_hour_key(lat, lon, dt))


async def set_hour(lat: float, lon: float, dt: datetime, value: dict) -> None:
    await _safe_set(_hour_key(lat, lon, dt), value)


async def get_stale_current(lat: float, lon: float) -> dict | None:
    return await _safe_get(_stale_key(_current_key(lat, lon)))


async def get_stale_hour(lat: float, lon: float, dt: datetime) -> dict | None:
    return await _safe_get(_stale_key(_hour_key(lat, lon, dt)))
