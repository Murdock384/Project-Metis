"""Measures how well a plan treats its deadlines."""

from datetime import date

from app.core.scheduling.timeline import Timeline
from app.core.scheduling.types import Plan, PlanRequest, PlanTask


class Deadlines:
    """Answers which work is due, what misses its deadline and what is left late."""

    @staticmethod
    def due_tasks(request: PlanRequest) -> list[PlanTask]:
        """Tasks due within the horizon. Overdue ones can't be saved by any
        plan, so they don't count."""
        horizon_end = Timeline.work_days(request)[-1].end
        return [t for t in request.tasks if t.deadline and request.now < t.deadline <= horizon_end]

    @staticmethod
    def by_importance(tasks: list[PlanTask]) -> list[list[PlanTask]]:
        """Groups of equal importance, most important first."""
        levels = sorted({task.importance for task in tasks}, reverse=True)
        return [[task for task in tasks if task.importance == level] for level in levels]

    @staticmethod
    def is_avoidably_late(request: PlanRequest, task: PlanTask, day: date) -> bool:
        """Whether work on `day` is left to the due date. Work due today has no
        earlier day."""
        today = request.now.astimezone(request.preferences.tz).date()
        return day == Deadlines._due_date(request, task) != today

    @staticmethod
    def weighted_missing(tasks: list[PlanTask], plan: Plan) -> int:
        """Minutes left out, times importance."""
        left = {entry.task_id: entry.minutes for entry in plan.unscheduled}
        return sum(task.importance * left.get(task.id, 0) for task in tasks)

    @staticmethod
    def missing_by_importance(request: PlanRequest, plan: Plan) -> tuple[int, ...]:
        groups = Deadlines.by_importance(Deadlines.due_tasks(request))
        return tuple(Deadlines.weighted_missing(group, plan) for group in groups)

    @staticmethod
    def outcome(request: PlanRequest, plan: Plan) -> tuple[int, ...]:
        """Lower is better: work missing its deadline, then work left to the
        day it is due."""
        late = Deadlines.due_day_minutes(request, plan)
        weighted = sum(
            task.importance * late.get(task.id, 0) for task in Deadlines.due_tasks(request)
        )
        return (*Deadlines.missing_by_importance(request, plan), weighted)

    @staticmethod
    def gain(request: PlanRequest, plan: Plan) -> tuple[int, ...]:
        """What is worth working longer for; lower is better. Fitting more work
        counts, and so does being done before the due date, but not merely
        leaving less for that day."""
        *missing, late = Deadlines.outcome(request, plan)
        return (*missing, int(late > 0))

    @staticmethod
    def last_tight_date(request: PlanRequest, plan: Plan) -> date | None:
        """The due date of the last task that doesn't fit or needs its due date."""
        missing = {entry.task_id for entry in plan.unscheduled}
        tight = missing | Deadlines.due_day_minutes(request, plan).keys()
        dates = [
            Deadlines._due_date(request, task)
            for task in Deadlines.due_tasks(request)
            if task.id in tight
        ]
        return max(dates, default=None)

    @staticmethod
    def due_day_minutes(request: PlanRequest, plan: Plan) -> dict[int, int]:
        """Avoidably late work, per task."""
        tasks = {task.id: task for task in request.tasks}
        minutes: dict[int, int] = {}
        for session in plan.sessions:
            day = session.start.astimezone(request.preferences.tz).date()
            if Deadlines.is_avoidably_late(request, tasks[session.task_id], day):
                minutes[session.task_id] = minutes.get(session.task_id, 0) + session.minutes
        return minutes

    @staticmethod
    def _due_date(request: PlanRequest, task: PlanTask) -> date | None:
        return task.deadline.astimezone(request.preferences.tz).date() if task.deadline else None
