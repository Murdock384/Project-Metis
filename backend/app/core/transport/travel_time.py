"""How much time to keep free for trips before the exact route is known."""

from dataclasses import dataclass
from datetime import datetime, time, timedelta
from enum import StrEnum
from zoneinfo import ZoneInfo

ASSUMED_MINUTES = 30
STEP_MINUTES = 5


class TravelSource(StrEnum):
    USER = "user"
    GOOGLE = "google"
    # Nothing better is known.
    ASSUMED = "assumed"


@dataclass(frozen=True)
class Reserve:
    minutes: int
    source: TravelSource | None = None


class TravelTime:
    """Decides the reserve, each way."""

    @staticmethod
    def reserve(has_location: bool, known_minutes: int | None, source: str | None) -> Reserve:
        if known_minutes is not None:
            return Reserve(known_minutes, TravelSource(source or TravelSource.USER))
        if has_location:
            return Reserve(ASSUMED_MINUTES, TravelSource.ASSUMED)
        return Reserve(0)

    @staticmethod
    def from_route(leave: datetime, arrival: datetime) -> int:
        """Rounded up, because the real departure will differ a little."""
        minutes = (arrival - leave) / timedelta(minutes=1)
        return max(STEP_MINUTES, int(-(-minutes // STEP_MINUTES)) * STEP_MINUTES)

    @staticmethod
    def typical_arrival(now: datetime, tz: ZoneInfo) -> datetime:
        """Noon on the next weekday: an ordinary timetable."""
        day = now.astimezone(tz).date() + timedelta(days=1)
        while day.weekday() >= 5:
            day += timedelta(days=1)
        return datetime.combine(day, time(12), tzinfo=tz)
