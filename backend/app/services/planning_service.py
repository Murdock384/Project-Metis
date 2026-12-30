"""Loads what the scheduler needs, runs it and saves the result."""

from collections.abc import Iterable
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.scheduling.event_rules import EventRules
from app.core.scheduling.progress import TaskProgress
from app.core.scheduling.solver import MetisScheduler
from app.core.scheduling.types import (
    FixedBlock,
    PlannedSession,
    PlanPreferences,
    PlanRequest,
    PlanStrategy,
    PlanTask,
)
from app.models.scheduled_event import ScheduledEvent
from app.models.task import Task
from app.models.user_preference import UserPreference


def _preferences(stored: UserPreference) -> PlanPreferences:
    return PlanPreferences(
        timezone=stored.timezone,
        work_start_hour=stored.work_start_hour,
        work_end_hour=stored.work_end_hour,
        horizon_days=stored.horizon_days,
        slot_minutes=stored.slot_minutes,
        peak_focus_start_hour=stored.peak_focus_start_hour,
        peak_focus_end_hour=stored.peak_focus_end_hour,
        min_break_minutes=stored.min_break_minutes,
        max_daily_minutes=stored.max_daily_task_minutes,
        preferred_categories=frozenset(stored.preferred_categories or []),
        disliked_categories=frozenset(stored.disliked_categories or []),
    )


def _plan_task(task: Task) -> PlanTask:
    planned = [(e.status, e.start_time, e.end_time) for e in task.scheduled_events]
    return PlanTask(
        id=task.id,
        title=task.title,
        remaining_minutes=TaskProgress.unplanned_minutes(task.remaining_minutes, planned),
        importance=task.urgency,
        difficulty=task.difficulty,
        deadline=task.deadline,
        earliest_start=task.earliest_start,
        splittable=task.splittable,
        min_session_minutes=task.min_session_minutes,
        max_session_minutes=task.max_session_minutes,
        category=task.category,
    )


def load_plan_request(
    db: Session, user_id: int, preference: UserPreference, now: datetime
) -> PlanRequest:
    """The user's pending tasks and everything already on the calendar."""
    tasks = db.scalars(
        select(Task).where(Task.user_id == user_id, Task.status == "pending").order_by(Task.id)
    )
    existing = db.scalars(
        select(ScheduledEvent)
        .where(ScheduledEvent.user_id == user_id)
        .order_by(ScheduledEvent.id)
    )
    return PlanRequest(
        now=now,
        tasks=tuple(_plan_task(task) for task in tasks),
        fixed=tuple(
            FixedBlock(
                title=e.title,
                start=e.start_time,
                end=e.end_time,
                counts_toward_limit=e.event_type == "task",
                is_exam=EventRules.is_exam(e.category),
            )
            for e in existing
        ),
        preferences=_preferences(preference),
    )


def save_sessions(
    db: Session, user_id: int, sessions: Iterable[PlannedSession], left_out: set[int]
) -> list[ScheduledEvent]:
    """Adds the sessions to the calendar. The caller commits.

    Tasks in `left_out` still have work without a place, so they stay pending
    and are picked up again next time.
    """
    events = []
    for session in sessions:
        task = db.get(Task, session.task_id)
        events.append(
            ScheduledEvent(
                task=task,
                user_id=user_id,
                title=task.title,
                event_type="task",
                start_time=session.start,
                end_time=session.end,
                location=task.location,
                source="scheduler",
            )
        )
        if task.id not in left_out:
            task.status = "scheduled"
    db.add_all(events)
    return events


def schedule_pending_tasks(
    db: Session, user_id: int, preference: UserPreference, now: datetime
) -> tuple[list[ScheduledEvent], int, int]:
    """Plans pending tasks and saves the result without asking.

    Returns the new events and how many tasks fitted fully and did not.
    """
    request = load_plan_request(db, user_id, preference, now)
    if not request.tasks:
        return [], 0, 0

    # This can't ask, so it keeps to the user's limit.
    plan = MetisScheduler.plan(request, PlanStrategy.PROTECT_IMPORTANT)
    left_out = {entry.task_id for entry in plan.unscheduled}
    events = save_sessions(db, user_id, plan.sessions, left_out)
    # Tasks whose work is already covered get no session, but are planned too.
    for task in request.tasks:
        if task.id not in left_out:
            db.get(Task, task.id).status = "scheduled"
    db.commit()
    return events, len(request.tasks) - len(left_out), len(left_out)
