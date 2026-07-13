from datetime import datetime, timedelta

import pytest

from app.errors import AppError
from app.weather import cache, service

# All tests in this module share one event loop (matching production, where
# the module-level Redis client lives for the app's lifetime on one loop) --
# per-function loops would leave `cache._redis`'s connection bound to a loop
# that's already closed by the time the next test runs.
pytestmark = pytest.mark.asyncio(loop_scope="session")


async def test_resolve_location_single_match():
    candidate = await service.resolve_location("Tokyo")
    assert candidate.name == "Tokyo"
    assert candidate.country == "Japan"


async def test_resolve_location_ambiguous():
    with pytest.raises(AppError) as exc_info:
        await service.resolve_location("London")
    assert exc_info.value.code == "LOCATION_AMBIGUOUS"
    assert len(exc_info.value.details["candidates"]) > 1


async def test_resolve_location_not_found():
    with pytest.raises(AppError) as exc_info:
        await service.resolve_location("asdkjqwepoiuqwe")
    assert exc_info.value.code == "LOCATION_NOT_FOUND"


async def test_get_current_weather_cache_hit_on_second_call():
    candidate = await service.resolve_location("Mumbai")

    first = await service.get_current_weather(candidate.lat, candidate.lon)
    assert first.stale is False
    assert "temp_c" in first.data

    second = await service.get_current_weather(candidate.lat, candidate.lon)
    assert second.from_cache is True
    assert second.data["temp_c"] == first.data["temp_c"]


async def test_get_hour_weather_returns_none_beyond_forecast_horizon():
    candidate = await service.resolve_location("Mumbai")
    far_future = datetime.now() + timedelta(days=365)

    result = await service.get_hour_weather(candidate.lat, candidate.lon, far_future)
    assert result is None


async def test_stale_fallback_when_weather_api_fails(monkeypatch):
    candidate = await service.resolve_location("Tokyo")

    # Warm the cache (and its stale backup copy) with a real fetch first.
    await service.get_current_weather(candidate.lat, candidate.lon)

    # Force the current-conditions cache entry to look like a miss so the
    # service is forced down the "call WeatherAPI" path, then simulate the
    # provider being down -- this exercises FR13's fallback-to-stale logic
    # without needing to actually take WeatherAPI offline.
    async def _always_miss(lat, lon):
        return None

    async def _raise_unavailable(lat, lon, days):
        raise AppError("WEATHER_SERVICE_UNAVAILABLE", "simulated outage", status_code=503)

    monkeypatch.setattr(cache, "get_current", _always_miss)
    monkeypatch.setattr(service.client, "fetch_forecast", _raise_unavailable)

    result = await service.get_current_weather(candidate.lat, candidate.lon)
    assert result.stale is True
    assert result.stale_as_of is not None


async def test_redis_down_degrades_to_direct_api_call(monkeypatch):
    from redis.exceptions import RedisError

    async def _boom(*args, **kwargs):
        raise RedisError("simulated redis outage")

    class _BoomRedis:
        get = staticmethod(_boom)
        set = staticmethod(_boom)

    monkeypatch.setattr(cache, "_get_redis", lambda: _BoomRedis())

    candidate = await service.resolve_location("Tokyo")
    result = await service.get_current_weather(candidate.lat, candidate.lon)
    assert result.stale is False
    assert "temp_c" in result.data
