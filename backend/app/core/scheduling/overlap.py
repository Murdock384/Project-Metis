from collections.abc import Iterable
from datetime import datetime


class OverlapRule:
    """Decides whether a stretch of time collides with others."""

    @staticmethod
    def collides(
        start: datetime, end: datetime, taken: Iterable[tuple[datetime, datetime]]
    ) -> bool:
        return any(other_start < end and start < other_end for other_start, other_end in taken)
