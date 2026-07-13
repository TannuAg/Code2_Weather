import logging

import httpx

from app.config import settings
from app.errors import AppError

logger = logging.getLogger("app.weather.client")

TIMEOUT_SECONDS = 10.0


async def search_location(query: str) -> list[dict]:
    """Resolve free-text location -> candidate list via WeatherAPI's search endpoint.

    Called before forecast.json so we can detect "no match" / "multiple matches"
    ourselves (FR6) instead of letting forecast.json silently best-guess a q=<text>.
    """
    async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS) as http:
        try:
            resp = await http.get(
                f"{settings.weather_api_base_url}/search.json",
                params={"key": settings.weather_api_key, "q": query},
            )
        except httpx.RequestError as exc:
            logger.warning("WeatherAPI search request failed: %s", exc)
            raise AppError(
                "WEATHER_SERVICE_UNAVAILABLE", "Could not reach the weather provider.", status_code=503
            ) from exc

    if resp.status_code == 400:
        # WeatherAPI returns 400 (e.g. error code 1006) for queries with no match at all.
        return []
    if resp.status_code >= 500:
        raise AppError("WEATHER_SERVICE_UNAVAILABLE", "Weather provider is unavailable.", status_code=503)
    try:
        resp.raise_for_status()
    except httpx.HTTPStatusError as exc:
        logger.warning("WeatherAPI search returned unexpected status: %s", exc)
        raise AppError("WEATHER_SERVICE_UNAVAILABLE", "Weather provider is unavailable.", status_code=503) from exc

    return resp.json()


async def fetch_forecast(lat: float, lon: float, days: int) -> dict:
    """Fetch current conditions + hourly forecast for a resolved lat/lon."""
    async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS) as http:
        try:
            resp = await http.get(
                f"{settings.weather_api_base_url}/forecast.json",
                params={
                    "key": settings.weather_api_key,
                    "q": f"{lat},{lon}",
                    "days": days,
                    "aqi": "no",
                    "alerts": "no",
                },
            )
        except httpx.RequestError as exc:
            logger.warning("WeatherAPI forecast request failed: %s", exc)
            raise AppError(
                "WEATHER_SERVICE_UNAVAILABLE", "Could not reach the weather provider.", status_code=503
            ) from exc

    if resp.status_code >= 500:
        raise AppError("WEATHER_SERVICE_UNAVAILABLE", "Weather provider is unavailable.", status_code=503)
    try:
        resp.raise_for_status()
    except httpx.HTTPStatusError as exc:
        logger.warning("WeatherAPI forecast returned unexpected status: %s", exc)
        raise AppError("WEATHER_SERVICE_UNAVAILABLE", "Weather provider is unavailable.", status_code=503) from exc

    return resp.json()
