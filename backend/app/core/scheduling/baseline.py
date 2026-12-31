"""The simple scheduler Metis is compared against.

It follows the published rules in the thesis notes: earliest deadline first,
ties broken by importance, each task in its earliest feasible slot, and
unscheduled when nothing fits. It ignores focus hours, balance and stability
on purpose, so keep improvements out of this file.
"""

from datetime import datetime, timedelta

from app.core.scheduling.timeline import Interval, Timeline, WorkDay
from app.core.scheduling.types import (
    SAME_TASK_GAP_MINUTES,
    Plan,
    PlannedSession,
    PlanRequest,
    PlanTask,
    UnscheduledWork,
)
from app.core.scheduling.unscheduled import UnscheduledExplainer


class BaselineScheduler:
    """Earliest deadline first, earliest feasible slot."""

    @staticmethod
    def plan(request: PlanRequest) -> Plan:
        days = Timeline.work_days(request)
        minutes_left = {day.day: Timeline.allowance(day, request) for day in days}

        sessions: list[PlannedSession] = []
        unscheduled: list[UnscheduledWork] = []

        def priority(task: PlanTask):
            has_no_deadline = task.deadline is None
            return (has_no_deadline, task.deadline or request.now, -task.importance, task.id)

        for task in sorted(request.tasks, key=priority):
            remaining = task.remaining_minutes
            while remaining > 0:
                placed = BaselineScheduler._earliest_session(
                    request, task, remaining, days, minutes_left, sessions
                )
                if placed is None:
                    break
                day, session = placed
                sessions.append(session)
                minutes_left[day.day] -= session.minutes
                remaining -= session.minutes
            if remaining > 0:
                reason = UnscheduledExplainer.reason(request, task)
                unscheduled.append(UnscheduledWork(task.id, remaining, reason))

        return Plan(tuple(sorted(sessions, key=lambda s: s.start)), tuple(unscheduled))

    @staticmethod
    def _earliest_session(
        request: PlanRequest,
        task: PlanTask,
        remaining: int,
        days: list[WorkDay],
        minutes_left: dict,
        sessions: list[PlannedSession],
    ) -> tuple[WorkDay, PlannedSession] | None:
        not_before = Timeline.earliest_start(request, task)
        busy = BaselineScheduler._busy_for(request, task, sessions)

        for day in days:
            latest_end = min(day.end, task.deadline) if task.deadline else day.end
            earliest = max(day.start, not_before)
            for gap_start, gap_end in Timeline.free_intervals(earliest, latest_end, busy):
                start = day.next_slot(gap_start)
                available = min(
                    int((gap_end - start).total_seconds() // 60), minutes_left[day.day]
                )
                length = BaselineScheduler._session_length(
                    task, remaining, available, request.preferences.slot_minutes
                )
                if length:
                    end = start + timedelta(minutes=length)
                    return day, PlannedSession(task.id, start, end)
        return None

    @staticmethod
    def _busy_for(
        request: PlanRequest, task: PlanTask, sessions: list[PlannedSession]
    ) -> list[Interval]:
        """Everything already on the calendar, widened by the required breaks."""

        def widened(start: datetime, end: datetime, gap: timedelta) -> Interval:
            return start - gap, end + gap

        min_break = request.preferences.min_break
        same_task_gap = max(min_break, timedelta(minutes=SAME_TASK_GAP_MINUTES))
        busy = Timeline.busy_for(request, task)
        travel = {other.id: other.travel for other in request.tasks}
        for session in sessions:
            gap = same_task_gap if session.task_id == task.id else min_break
            gap += task.travel + travel[session.task_id]
            busy.append(widened(session.start, session.end, gap))
        return busy

    @staticmethod
    def _session_length(task: PlanTask, remaining: int, available: int, slot_minutes: int) -> int:
        """How long a session to place in a gap of `available` minutes, 0 if none."""
        if not task.splittable:
            return remaining if available >= remaining else 0

        longest = min(available, task.max_session_minutes)
        if longest >= remaining:
            return remaining

        length = longest - longest % slot_minutes
        leftover = remaining - length
        if leftover < task.min_session_minutes:
            # Shorten this session so the last one isn't a tiny remainder.
            shorter = remaining - task.min_session_minutes
            shorter -= shorter % slot_minutes
            if shorter >= task.min_session_minutes:
                length = shorter
        return length if length >= task.min_session_minutes else 0
