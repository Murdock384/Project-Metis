"""Loads what the scheduler needs, runs it and saves the result."""

import hashlib
import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.scheduling.event_rules import EventRules
from app.core.scheduling.progress import UPCOMING, SessionState, TaskProgress
from app.core.scheduling.rescheduler import Rescheduler
from app.core.scheduling.solver import MetisScheduler
from app.core.scheduling.types import (
    CurrentSession,
    FixedBlock,
    PlannedSession,
    PlanPreferences,
    PlanRequest,
    PlanStrategy,
    PlanTask,
)
from app.core.transport.travel_time import Reserve, TravelTime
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


def session_status(event: ScheduledEvent, now: datetime) -> str:
    """What the stored status means now. Commitments and trips have no outcome."""
    if event.event_type != "task":
        return event.status
    return SessionState.status(event.status, event.start_time, event.end_time, now)


def _sessions(task: Task, now: datetime) -> list[tuple[str, datetime, datetime]]:
    return [(session_status(e, now), e.start_time, e.end_time) for e in task.scheduled_events]


def waiting_minutes(task: Task, now: datetime) -> int:
    """Work that has no place on the calendar yet."""
    return TaskProgress.unplanned_minutes(task.remaining_minutes, _sessions(task, now))


def refresh_task_status(task: Task, now: datetime) -> None:
    task.status = TaskProgress.planning_status(
        task.estimated_minutes, task.completed_minutes, _sessions(task, now)
    )


def reserve_for(task: Task) -> Reserve:
    """Time to keep free for each trip to and from this task."""
    return TravelTime.reserve(task.location is not None, task.travel_minutes, task.travel_source)


def _plan_task(task: Task, now: datetime) -> PlanTask:
    return PlanTask(
        id=task.id,
        title=task.title,
        remaining_minutes=waiting_minutes(task, now),
        importance=task.urgency,
        difficulty=task.difficulty,
        deadline=task.deadline,
        earliest_start=task.earliest_start,
        preferred_time=task.preferred_time,
        splittable=task.splittable,
        min_session_minutes=task.min_session_minutes,
        max_session_minutes=task.max_session_minutes,
        category=task.category,
        travel_minutes=reserve_for(task).minutes,
    )


@dataclass(frozen=True)
class Calendar:
    """The user's calendar, as the scheduler sees it."""

    # Tasks hold only the work without a place. The sessions in `current` are
    # not among the fixed blocks.
    request: PlanRequest
    current: tuple[CurrentSession, ...]
    # Changes whenever the tasks, calendar or preferences do.
    version: str
    has_missed_work: bool


def load_calendar(
    db: Session,
    user_id: int,
    preference: UserPreference,
    now: datetime,
    moving: int | None = None,
) -> Calendar:
    """`moving` is an event the user wants moved, even if it is pinned or has
    already started."""
    tasks = db.scalars(
        select(Task).where(Task.user_id == user_id, Task.status != "done").order_by(Task.id)
    ).all()
    events = db.scalars(
        select(ScheduledEvent)
        .where(ScheduledEvent.user_id == user_id)
        .order_by(ScheduledEvent.id)
    ).all()
    open_tasks = {task.id for task in tasks}
    # Trips Metis planned belong to their session: they move or lapse with it.
    trip_lengths: dict[int, int] = {}
    for event in events:
        if _session_of_trip(event) is not None:
            length = SessionState.minutes(event.start_time, event.end_time)
            target = _session_of_trip(event)
            trip_lengths[target] = max(length, trip_lengths.get(target, 0))

    current, fixed = [], []
    for event in events:
        if _session_of_trip(event) is not None:
            continue
        status = session_status(event, now)
        travel = trip_lengths.get(event.id, 0)
        if event.task and status in UPCOMING:
            travel = travel or reserve_for(event.task).minutes
        is_flexible = EventRules.is_flexible(
            event.event_type, event.pinned, status, event.start_time, now
        )
        was_asked = event.id == moving and status in UPCOMING
        if event.task_id in open_tasks and (is_flexible or was_asked):
            current.append(
                CurrentSession(
                    event_id=event.id,
                    task_id=event.task_id,
                    start=event.start_time,
                    end=event.end_time,
                    travel_minutes=travel,
                )
            )
            continue
        end = SessionState.worked_until(
            status, event.start_time, event.end_time, event.completed_minutes
        )
        if end is None:
            continue
        fixed.append(
            FixedBlock(
                title=event.title,
                start=event.start_time,
                end=end,
                counts_toward_limit=event.event_type == "task",
                is_exam=EventRules.is_exam(event.category),
                task_id=event.task_id,
                travel_minutes=travel,
            )
        )
    request = PlanRequest(
        now=now,
        tasks=tuple(_plan_task(task, now) for task in tasks),
        fixed=tuple(fixed),
        preferences=_preferences(preference),
    )
    statuses = {event.id: session_status(event, now) for event in events}
    waiting = {task.id for task in request.tasks if task.remaining_minutes}
    return Calendar(
        request,
        tuple(current),
        _version(request, events, statuses),
        any(e.task_id in waiting and statuses[e.id] in ("missed", "partial") for e in events),
    )


def _session_of_trip(event: ScheduledEvent) -> int | None:
    """The session a trip was planned around, if Metis planned it."""
    schedule = event.transport_schedule
    return schedule.target_event_id if schedule and schedule.direction else None


def _version(
    request: PlanRequest, events: Sequence[ScheduledEvent], statuses: dict[int, str]
) -> str:
    """Time passing alone doesn't count, unless a session becomes missed."""
    preferences = request.preferences.model_dump(mode="json")
    # Sets have no fixed order.
    preferences = {k: sorted(v) if isinstance(v, list) else v for k, v in preferences.items()}
    calendar = [
        [
            event.id,
            event.task_id,
            event.title,
            event.category,
            event.start_time.isoformat(),
            event.end_time.isoformat(),
            event.pinned,
            event.completed_minutes,
            "upcoming" if statuses[event.id] in UPCOMING else statuses[event.id],
        ]
        for event in events
    ]
    tasks = [task.model_dump(mode="json") for task in request.tasks]
    text = json.dumps([tasks, calendar, preferences], sort_keys=True)
    return hashlib.sha256(text.encode()).hexdigest()


def add_session(db: Session, user_id: int, session: PlannedSession) -> ScheduledEvent:
    """Puts a new session on the calendar. The caller commits."""
    task = db.get(Task, session.task_id)
    event = ScheduledEvent(
        task=task,
        user_id=user_id,
        title=task.title,
        event_type="task",
        start_time=session.start,
        end_time=session.end,
        location=task.location,
        source="scheduler",
        status="planned",
        completed_minutes=0,
    )
    db.add(event)
    return event


def schedule_pending_tasks(
    db: Session, user_id: int, preference: UserPreference, now: datetime
) -> tuple[list[ScheduledEvent], int, int]:
    """Plans work without a place and saves the result without asking.

    Returns the new events and how many tasks fitted fully and did not.
    """
    calendar = load_calendar(db, user_id, preference, now)
    # This can't ask, so it moves nothing and keeps to the user's limit.
    request = Rescheduler.keep_all(calendar.request, calendar.current).request
    events: list[ScheduledEvent] = []
    left_out: set[int] = set()
    if request.tasks:
        plan = MetisScheduler.plan(request, PlanStrategy.PROTECT_IMPORTANT)
        left_out = {entry.task_id for entry in plan.unscheduled}
        events = [add_session(db, user_id, session) for session in plan.sessions]
    for task in calendar.request.tasks:
        refresh_task_status(db.get(Task, task.id), now)
    db.commit()
    return events, len(request.tasks) - len(left_out), len(left_out)
