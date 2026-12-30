"""One convention for event times: naive datetimes in the user's local time.

The solver reasons in local working hours and SQLite drops timezone metadata,
so offsets are resolved once, at the API boundary, using these helpers.
"""

from datetime import datetime
from typing import Annotated
from zoneinfo import ZoneInfo

from pydantic import AfterValidator

from app.core.config import settings


def to_local(value: datetime) -> datetime:
    """Convert an offset-aware datetime to naive local time. Naive input is
    already local by convention and passes through."""
    if value.tzinfo is None:
        return value
    return value.astimezone(ZoneInfo(settings.user_timezone)).replace(tzinfo=None)


def local_now() -> datetime:
    return datetime.now(ZoneInfo(settings.user_timezone)).replace(tzinfo=None)


LocalDatetime = Annotated[datetime, AfterValidator(to_local)]
