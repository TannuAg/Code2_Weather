import logging
from datetime import datetime

from app.config import settings
from app.errors import AppError
from app.schemas.weather import LocationCandidate, WeatherResult
from app.weather import cache, client

logger = logging.getLogger("app.weather.service")


async def resolve_location(query: str) -> LocationCandidate:
    """Resolve free text to exactly one location, or raise (never guess -- FR6)."""
    matches = await client.search_location(query)

    if not matches:
        raise AppError("LOCATION_NOT_FOUND", f"No location found matching '{query}'.", status_code=404)

    if len(matches) > 1:
        candidates = [
            LocationCandidate(
                name=m["name"], region=m.get("region", ""), country=m.get("country", ""), lat=m["lat"], lon=m["lon"]
            )
            for m in matches
        ]
        raise AppError(
            "LOCATION_AMBIGUOUS",
            f"Multiple locations match '{query}'; please specify which one.",
            status_code=409,
            details={"candidates": [c.model_dump() for c in candidates]},
        )

    m = matches[0]
    return LocationCandidate(
        name=m["name"], region=m.get("region", ""), country=m.get("country", ""), lat=m["lat"], lon=m["lon"]
    )


async def _cache_all_hours(lat: float, lon: float, forecast: dict) -> None:
    for day in forecast.get("forecastday", []):
        for hour in day.get("hour", []):
            dt = datetime.strptime(hour["time"], "%Y-%m-%d %H:%M")
            await cache.set_hour(lat, lon, dt, hour)


async def get_current_weather(lat: float, lon: float) -> WeatherResult:
    """Current conditions: Redis GET -> miss -> WeatherAPI -> Redis SET (FR8)."""
    cached = await cache.get_current(lat, lon)
    if cached is not None:
        logger.info("cache hit: current %s,%s", lat, lon)
        return WeatherResult(data=cached, stale=False, from_cache=True)

    logger.info("cache miss: current %s,%s -- calling WeatherAPI", lat, lon)
    try:
        forecast = await client.fetch_forecast(lat, lon, days=settings.weather_forecast_days)
    except AppError:
        stale = await cache.get_stale_current(lat, lon)
        if stale is not None:
            logger.warning("WeatherAPI down -- serving stale current for %s,%s", lat, lon)
            return WeatherResult(data=stale, stale=True, stale_as_of=stale.get("_cached_at"), from_cache=True)
        raise

    current = forecast["current"]
    await cache.set_current(lat, lon, current)
    await _cache_all_hours(lat, lon, forecast)
    return WeatherResult(data=current, stale=False, from_cache=False)


async def get_hour_weather(lat: float, lon: float, target_dt: datetime) -> WeatherResult | None:
    """Specific-hour forecast: Redis GET -> miss -> WeatherAPI -> Redis SET (FR8).

    Returns None if the fetched forecast window doesn't cover target_dt --
    Phase 4 turns that into the OUT_OF_FORECAST_RANGE response.
    """
    cached = await cache.get_hour(lat, lon, target_dt)
    if cached is not None:
        logger.info("cache hit: hour %s %s,%s", target_dt, lat, lon)
        return WeatherResult(data=cached, stale=False, from_cache=True)

    logger.info("cache miss: hour %s %s,%s -- calling WeatherAPI", target_dt, lat, lon)
    try:
        forecast = await client.fetch_forecast(lat, lon, days=settings.weather_forecast_days)
    except AppError:
        stale = await cache.get_stale_hour(lat, lon, target_dt)
        if stale is not None:
            logger.warning("WeatherAPI down -- serving stale hour %s for %s,%s", target_dt, lat, lon)
            return WeatherResult(data=stale, stale=True, stale_as_of=stale.get("_cached_at"), from_cache=True)
        raise

    await cache.set_current(lat, lon, forecast["current"])
    await _cache_all_hours(lat, lon, forecast)

    for day in forecast.get("forecastday", []):
        for hour in day.get("hour", []):
            if hour["time"] == target_dt.strftime("%Y-%m-%d %H:00"):
                return WeatherResult(data=hour, stale=False, from_cache=False)

    return None
