"""The choices for one session the user can't or didn't do.

Every other session stays where it is, so a choice is only offered if it works
without moving anything.
"""

from datetime import datetime, time, timedelta

from app.core.scheduling.solver import SECONDS_PER_LEVEL, MetisScheduler
from app.core.scheduling.timeline import Timeline
from app.core.scheduling.types import (
    FixedBlock,
    OptionKind,
    Plan,
    PlannedSession,
    PlanOption,
    PlanRequest,
    PlanTask,
)
from app.core.scheduling.validator import PlanValidator


class SessionChoices:
    """Finds the choices that really fit."""

    @staticmethod
    def build(
        request: PlanRequest, seconds_per_level: float = SECONDS_PER_LEVEL
    ) -> tuple[PlanOption, ...]:
        """`request` has one task, holding only the work of this session."""
        (task,) = request.tasks
        found = {
            OptionKind.LATER_TODAY: SessionChoices._later_today(request, task, seconds_per_level),
            OptionKind.SMALL_START: SessionChoices._small_start(request, task, seconds_per_level),
            OptionKind.POSTPONE: SessionChoices._postpone(request, task, seconds_per_level),
        }
        return tuple(
            PlanOption(kind, plan)
            for kind, plan in found.items()
            if plan and not plan.unscheduled and not PlanValidator.validate(request, plan)
        )

    @staticmethod
    def _plan(request: PlanRequest, task: PlanTask, seconds: float, **changes) -> Plan:
        changed = request.model_copy(update={"tasks": (task.model_copy(update=changes),)})
        return MetisScheduler.plan(changed, seconds_per_level=seconds)

    @staticmethod
    def _later_today(request: PlanRequest, task: PlanTask, seconds: float) -> Plan | None:
        today_ends = Timeline.work_days(request)[0].end
        deadline = min(task.deadline, today_ends) if task.deadline else today_ends
        return SessionChoices._plan(request, task, seconds, deadline=deadline)

    @staticmethod
    def _postpone(request: PlanRequest, task: PlanTask, seconds: float) -> Plan | None:
        tz = request.preferences.tz
        tomorrow = request.now.astimezone(tz).date() + timedelta(days=1)
        earliest = datetime.combine(tomorrow, time(tzinfo=tz))
        if task.earliest_start:
            earliest = max(earliest, task.earliest_start)
        return SessionChoices._plan(request, task, seconds, earliest_start=earliest)

    @staticmethod
    def _small_start(request: PlanRequest, task: PlanTask, seconds: float) -> Plan | None:
        rest = task.remaining_minutes - task.min_session_minutes
        if not task.splittable or rest <= 0:
            return None
        start = Timeline.work_days(request)[0].next_slot(Timeline.earliest_start(request, task))
        end = start + timedelta(minutes=task.min_session_minutes)
        now_block = FixedBlock(
            title=task.title,
            start=start,
            end=end,
            counts_toward_limit=True,
            task_id=task.id,
            travel_minutes=task.travel_minutes,
        )
        around = request.model_copy(update={"fixed": (*request.fixed, now_block)})
        later = SessionChoices._plan(around, task, seconds, remaining_minutes=rest)
        first = PlannedSession(task.id, start, end)
        return Plan((first, *later.sessions), later.unscheduled)
