from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta

# Session statuses that still have work ahead of them.
UPCOMING = ("planned", "in_progress", "needs_check_in")
# How long after its end a session without an answer counts as missed.
ASSUME_MISSED_AFTER = timedelta(minutes=30)
# People don't start on the minute.
START_EARLY = timedelta(minutes=30)
# Time to read a proposal whose first session starts right away.
APPROVE_LATE = timedelta(minutes=10)

# (status, start, end)
Session = tuple[str, datetime, datetime]


class TaskProgress:
    """Rules for how a task's sessions determine its own state."""

    @staticmethod
    def remaining_minutes(estimated: int, completed: int, is_done: bool) -> int:
        return 0 if is_done else max(0, estimated - completed)

    @staticmethod
    def planning_status(
        estimated: int, completed: int, sessions: Iterable[Session]
    ) -> str:
        remaining = max(0, estimated - completed)
        if remaining == 0:
            return "done"
        waiting = TaskProgress.unplanned_minutes(remaining, sessions)
        return "pending" if waiting else "scheduled"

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


@dataclass(frozen=True)
class Outcome:
    status: str
    completed_minutes: int


class SessionState:
    """What a session's stored status means at a given moment. Working it out
    from the clock means nothing has to run in the background."""

    @staticmethod
    def status(stored: str, start: datetime, end: datetime, now: datetime) -> str:
        if stored not in UPCOMING:
            return stored
        if now >= end + ASSUME_MISSED_AFTER:
            return "missed"
        # Someone who said they started doesn't need to be asked until the end.
        ask_from = end if stored == "in_progress" else start + (end - start) / 2
        return "needs_check_in" if now >= ask_from else stored

    @staticmethod
    def minutes(start: datetime, end: datetime) -> int:
        return int((end - start).total_seconds() // 60)

    @staticmethod
    def can_start(status: str, start: datetime, now: datetime) -> bool:
        return status in UPCOMING and now >= start - START_EARLY

    @staticmethod
    def can_still_plan(start: datetime, now: datetime) -> bool:
        return now <= start + APPROVE_LATE

    @staticmethod
    def outcome(
        answer: str, start: datetime, end: datetime, completed_minutes: int | None
    ) -> Outcome:
        if answer == "done":
            return Outcome("completed", SessionState.minutes(start, end))
        if answer == "partial":
            return Outcome("partial", completed_minutes or 0)
        return Outcome("missed", 0)

    @staticmethod
    def worked_until(
        status: str, start: datetime, end: datetime, completed_minutes: int
    ) -> datetime | None:
        """When the session stops taking up time, or None if it never did."""
        if status == "missed":
            return None
        if status in ("completed", "partial"):
            return min(end, start + timedelta(minutes=completed_minutes))
        return end
