"""Checks a finished plan against every hard rule.

This deliberately shares no scheduling code with the baseline or the solver.
If they misunderstand the calendar, the validator should catch it rather than
repeat the mistake.
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.core.scheduling.types import (
    MOST_BUSY_MINUTES,
    MOST_TASK_MINUTES,
    SAME_TASK_GAP_MINUTES,
    FixedBlock,
    Plan,
    PlannedSession,
    PlanOption,
    PlanPreferences,
    PlanRequest,
    PlanTask,
)


@dataclass(frozen=True)
class Violation:
    rule: str
    message: str


class PlanValidator:
    """Reports every hard rule a plan breaks."""

    @staticmethod
    def validate(request: PlanRequest, plan: Plan) -> list[Violation]:
        tasks = {task.id: task for task in request.tasks}
        problems = []
        for session in plan.sessions:
            task = tasks.get(session.task_id)
            if task is None:
                problems.append(
                    Violation("unknown_task", f"Session for unknown task {session.task_id}")
                )
                continue
            problems += PlanValidator._check_session_time(request, task, session)
            problems += PlanValidator._check_fixed_blocks(request, task, session)
        problems += PlanValidator._check_gaps(request, plan.sessions)
        problems += PlanValidator._check_daily_limit(request, plan.sessions)
        for task in request.tasks:
            problems += PlanValidator._check_task_total(task, plan)
        return problems

    @staticmethod
    def validate_options(
        request: PlanRequest, options: tuple[PlanOption, ...]
    ) -> list[Violation]:
        """Checks each option against the limit it was allowed."""
        return [
            violation
            for option in options
            for violation in PlanValidator.validate(
                request.model_copy(update={"longer_days": option.longer_days}), option.plan
            )
        ]

    @staticmethod
    def _check_session_time(
        request: PlanRequest, task: PlanTask, session: PlannedSession
    ) -> list[Violation]:
        prefs = request.preferences
        start = session.start.astimezone(prefs.tz)
        end = session.end.astimezone(prefs.tz)
        last_day = request.now.astimezone(prefs.tz).date() + timedelta(
            days=prefs.horizon_days - 1
        )
        start_minute = start.hour * 60 + start.minute
        days_later = (end.date() - start.date()).days
        end_minute = days_later * 24 * 60 + end.hour * 60 + end.minute

        broken = {
            "duration": session.end <= session.start,
            "past": session.start - task.travel < request.now,
            "horizon": start.date() > last_day,
            "work_hours": start_minute < prefs.work_start_hour * 60
            or end_minute > prefs.work_end_hour * 60,
            "earliest_start": task.earliest_start is not None
            and session.start < task.earliest_start,
            "deadline": task.deadline is not None and session.end > task.deadline,
        }
        name = PlanValidator._name(task, session, prefs)
        return [
            Violation(rule, f"{name} breaks: {rule}")
            for rule, is_broken in broken.items()
            if is_broken
        ]

    @staticmethod
    def _check_fixed_blocks(
        request: PlanRequest, task: PlanTask, session: PlannedSession
    ) -> list[Violation]:
        name = PlanValidator._name(task, session, request.preferences)
        problems = []
        for block in request.fixed:
            gap = request.preferences.min_break
            if block.task_id == task.id:
                gap = max(gap, timedelta(minutes=SAME_TASK_GAP_MINUTES))
            gap += task.travel + timedelta(minutes=block.travel_minutes)
            if session.start < block.end and block.start < session.end:
                problems.append(Violation("overlap", f"{name} overlaps '{block.title}'"))
            elif session.start < block.end + gap and block.start < session.end + gap:
                problems.append(Violation("break", f"{name} is too close to '{block.title}'"))
        return problems

    @staticmethod
    def _check_gaps(
        request: PlanRequest, sessions: tuple[PlannedSession, ...]
    ) -> list[Violation]:
        ordered = sorted(sessions, key=lambda s: s.start)
        travel = {task.id: task.travel for task in request.tasks}
        problems = []
        for index, first in enumerate(ordered):
            for second in ordered[index + 1 :]:
                gap = request.preferences.min_break
                if first.task_id == second.task_id:
                    gap = max(gap, timedelta(minutes=SAME_TASK_GAP_MINUTES))
                gap += travel.get(first.task_id, timedelta())
                gap += travel.get(second.task_id, timedelta())
                if second.start >= first.end + gap:
                    continue
                rule = "overlap" if second.start < first.end else "break"
                times = f"{first.start:%d %b %H:%M %Z} and {second.start:%d %b %H:%M %Z}"
                problems.append(Violation(rule, f"Sessions at {times} are too close"))
        return problems

    @staticmethod
    def _check_daily_limit(
        request: PlanRequest, sessions: tuple[PlannedSession, ...]
    ) -> list[Violation]:
        """Task work already on the calendar counts; commitments only matter for
        the ceiling on longer days."""
        prefs = request.preferences
        planned = defaultdict(int)
        for session in sessions:
            planned[session.start.astimezone(prefs.tz).date()] += session.minutes

        problems = []
        for day, minutes in planned.items():
            midnight = datetime(day.year, day.month, day.day)
            # A set of minutes counts overlapping blocks only once.
            busy: set[int] = set()
            placed: set[int] = set()
            for block in request.fixed:
                taken = PlanValidator._working_minutes(block, midnight, prefs)
                busy |= taken
                if block.counts_toward_limit:
                    placed |= taken
            total = minutes + len(placed)
            limit = prefs.max_daily_minutes
            longer = request.longer_days
            if longer and day <= longer.until:
                room = min(MOST_TASK_MINUTES, MOST_BUSY_MINUTES - len(busy - placed)) - limit
                limit += max(0, min(longer.extra_minutes, room))
            if total > limit:
                message = f"{day} has {total} min, limit {limit}"
                problems.append(Violation("daily_limit", message))
        return problems

    @staticmethod
    def _working_minutes(
        block: FixedBlock, midnight: datetime, prefs: PlanPreferences
    ) -> set[int]:
        start, end = (
            int((time.astimezone(prefs.tz).replace(tzinfo=None) - midnight).total_seconds() // 60)
            for time in (block.start, block.end)
        )
        first = max(prefs.work_start_hour * 60, start)
        last = min(prefs.work_end_hour * 60, end)
        return set(range(first, last))

    @staticmethod
    def _check_task_total(task: PlanTask, plan: Plan) -> list[Violation]:
        lengths = [s.minutes for s in plan.sessions if s.task_id == task.id]
        scheduled = sum(lengths)
        left_out = sum(u.minutes for u in plan.unscheduled if u.task_id == task.id)
        is_complete = scheduled == task.remaining_minutes
        problems = []

        if scheduled + left_out != task.remaining_minutes:
            message = (
                f"'{task.title}' needs {task.remaining_minutes} min, but {scheduled} are "
                f"scheduled and {left_out} reported as not fitting"
            )
            problems.append(Violation("accounting", message))

        if not task.splittable:
            if len(lengths) > 1 or (lengths and not is_complete):
                message = f"'{task.title}' was split without permission"
                problems.append(Violation("splitting", message))
            return problems

        if any(length > task.max_session_minutes for length in lengths):
            problems.append(Violation("session_length", f"'{task.title}' has too long a session"))
        short = [length for length in lengths if length < task.min_session_minutes]
        # One short session is fine if it finishes the task.
        if len(short) > 1 or (short and not is_complete):
            problems.append(Violation("session_length", f"'{task.title}' has too short a session"))
        return problems

    @staticmethod
    def _name(task: PlanTask, session: PlannedSession, prefs: PlanPreferences) -> str:
        return f"'{task.title}' at {session.start.astimezone(prefs.tz):%a %d %b %H:%M}"
