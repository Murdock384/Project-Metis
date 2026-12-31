"""Explains why work could not be scheduled."""

from app.core.scheduling.timeline import Timeline
from app.core.scheduling.types import MOST_TASK_MINUTES, PlanRequest, PlanTask, UnscheduledReason


class UnscheduledExplainer:
    """Names the main reason a task did not fit."""

    @staticmethod
    def reason(request: PlanRequest, task: PlanTask) -> UnscheduledReason:
        prefs = request.preferences
        limit = prefs.max_daily_minutes
        if request.longer_days:
            limit = max(limit, min(limit + request.longer_days.extra_minutes, MOST_TASK_MINUTES))
        longest_day = min(limit, (prefs.work_end_hour - prefs.work_start_hour) * 60)
        if task.deadline is not None and task.deadline <= request.now:
            return UnscheduledReason.DEADLINE_PASSED
        if not task.splittable and task.remaining_minutes > longest_day:
            return UnscheduledReason.NEEDS_SPLITTING
        if task.deadline is not None and task.deadline <= Timeline.work_days(request)[-1].end:
            return UnscheduledReason.NO_ROOM_BEFORE_DEADLINE
        return UnscheduledReason.NO_ROOM_IN_HORIZON
