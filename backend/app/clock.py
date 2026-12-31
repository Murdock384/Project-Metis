"""The one place the backend reads the current time.

Everything else calls `utcnow()` instead of `datetime.now()`, so tests and the
dev tools can control what "now" means.
"""

from datetime import UTC, datetime, timedelta

_shift = timedelta()


def utcnow() -> datetime:
    return datetime.now(UTC) + _shift


def travel_to(moment: datetime | None) -> None:
    """Makes it `moment` now, and lets time run on from there. None goes back
    to the real time."""
    global _shift
    _shift = moment - datetime.now(UTC) if moment else timedelta()
