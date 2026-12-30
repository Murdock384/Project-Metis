from collections.abc import Iterable
from datetime import datetime, timedelta

# Session statuses that still have work ahead of them.
UPCOMING = ("planned", "in_progress")

# (status, start, end)
Session = tuple[str, datetime, datetime]


class TaskProgress:
    """Rules for how a task's sessions determine its own state."""

    @staticmethod
    def remaining_minutes(estimated: int, completed: int, is_done: bool) -> int:
        return 0 if is_done else max(0, estimated - completed)

    @staticmethod
    def status_after_removing_session(current: str, other_sessions: Iterable[str]) -> str:
        """A split task stays scheduled while it has other sessions to come."""
        if current == "done":
            return "done"
        has_upcoming = any(status in UPCOMING for status in other_sessions)
        return "scheduled" if has_upcoming else "pending"

    @staticmethod
    def unplanned_minutes(remaining: int, sessions: Iterable[Session]) -> int:
        """Remaining work that no upcoming session covers yet."""
        covered = sum(
            (end - start for status, start, end in sessions if status in UPCOMING), timedelta()
        )
        return max(0, remaining - int(covered.total_seconds() // 60))
