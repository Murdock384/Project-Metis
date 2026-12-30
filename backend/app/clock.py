"""The one place the backend reads the current time.

Everything else calls `utcnow()` instead of `datetime.now()`, so tests (and
later the dev tools) can control what "now" means.
"""

from datetime import UTC, datetime


def utcnow() -> datetime:
    return datetime.now(UTC)
