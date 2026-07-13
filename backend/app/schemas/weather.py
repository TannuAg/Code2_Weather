from datetime import datetime

from pydantic import BaseModel


class LocationCandidate(BaseModel):
    name: str
    region: str
    country: str
    lat: float
    lon: float


class WeatherResult(BaseModel):
    data: dict
    stale: bool
    stale_as_of: datetime | None = None
    from_cache: bool
