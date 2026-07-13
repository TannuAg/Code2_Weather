from typing import Literal

from pydantic import BaseModel, Field


class ExtractedIntent(BaseModel):
    location: str = Field(description="Location mentioned in the question, as free text (e.g. city name).")
    relative_day_offset: int = Field(description="0 = today, 1 = tomorrow, 2 = day after, etc.")
    hour: int | None = Field(
        default=None, ge=0, le=23, description="Specific hour (0-23) asked about, or null if unspecified."
    )
    question_type: Literal["temperature", "precipitation", "wind", "general"] = Field(
        description="Category of weather info being asked about."
    )
    assumed_default_time: bool = Field(
        default=False, description="True if the question had no discernible time reference and 'now' was assumed."
    )
