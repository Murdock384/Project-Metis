from anyio import from_thread
from fastapi import APIRouter, Depends, HTTPException
from pydantic import AwareDatetime
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.providers import get_route_providers
from app.api.v1.endpoints.preferences import get_or_create_preference
from app.clock import utcnow
from app.core.config import settings
from app.core.scheduling.event_rules import EventRules
from app.core.scheduling.progress import TaskProgress
from app.db.base import get_db
from app.models.scheduled_event import ScheduledEvent
from app.models.task import Task
from app.schemas.event import EventCreate, EventRead, EventUpdate
from app.services.event_service import to_event_read
from app.services.planning_service import session_status
from app.services.transport_service import Providers
from app.services.travel_service import delete_trips, request_exact_routes, sync_trips, trips_of

router = APIRouter(prefix="/events", tags=["events"])


@router.get("", response_model=list[EventRead])
def list_events(
    start: AwareDatetime | None = None,
    end: AwareDatetime | None = None,
    db: Session = Depends(get_db),
):
    stmt = select(ScheduledEvent).where(ScheduledEvent.user_id == settings.dev_user_id)
    if start:
        stmt = stmt.where(ScheduledEvent.end_time >= start)
    if end:
        stmt = stmt.where(ScheduledEvent.start_time <= end)
    stmt = stmt.order_by(ScheduledEvent.start_time)
    events = db.scalars(stmt).all()
    now = utcnow()
    return [to_event_read(e, e.task, now) for e in events]


@router.post("", response_model=EventRead, status_code=201)
def create_event(
    payload: EventCreate,
    db: Session = Depends(get_db),
    providers: Providers = Depends(get_route_providers),
):
    """Add a session for an existing task, or a commitment of its own.

    Anything the user places by hand is pinned, so the engine won't move it.
    With a location, trips from and to home are planned around it.
    """
    task = None
    if payload.task_id is not None:
        task = db.get(Task, payload.task_id)
        if task is None or task.user_id != settings.dev_user_id:
            raise HTTPException(status_code=404, detail="Task not found")
        task.status = "scheduled"

    location = payload.location.model_dump(mode="json") if payload.location else None
    entry = EventRules.manual_entry(has_task=task is not None)
    event = ScheduledEvent(
        task_id=task.id if task else None,
        user_id=settings.dev_user_id,
        title=task.title if task else payload.title,
        event_type=entry.event_type,
        category=None if task else payload.category,
        location=location or (task.location if task else None),
        start_time=payload.start_time,
        end_time=payload.end_time,
        source=entry.source,
        pinned=entry.pinned,
    )
    db.add(event)
    db.flush()
    if event.location:
        sync_trips(db, event, get_or_create_preference(db))
    db.commit()
    if event.location:
        # The event is saved at this point, whatever the route service answers.
        from_thread.run(request_exact_routes, db, settings.dev_user_id, providers, utcnow())
    db.refresh(event)
    return to_event_read(event, task, utcnow())


@router.patch("/{event_id}", response_model=EventRead)
def update_event(
    event_id: int,
    payload: EventUpdate,
    db: Session = Depends(get_db),
    providers: Providers = Depends(get_route_providers),
):
    event = db.get(ScheduledEvent, event_id)
    if event is None or event.user_id != settings.dev_user_id:
        raise HTTPException(status_code=404, detail="Event not found")

    updates = payload.model_dump(exclude_none=True)
    for field, value in updates.items():
        setattr(event, field, value)
    if event.end_time <= event.start_time:
        raise HTTPException(status_code=422, detail="end_time must be after start_time")

    outcome = EventRules.edit(
        was_moved="start_time" in updates or "end_time" in updates,
        requested_pin=updates.get("pinned"),
        has_route=event.transport_schedule is not None,
    )
    if outcome.source is not None:
        event.source = outcome.source
    if outcome.pinned is not None:
        event.pinned = outcome.pinned
    if outcome.route_is_stale:
        event.transport_schedule.status = "stale"
    has_moved_trips = ("start_time" in updates or "end_time" in updates) and bool(
        trips_of(db, event.id)
    )
    if has_moved_trips:
        sync_trips(db, event, get_or_create_preference(db))
    db.commit()
    # A session gets its route when a plan is approved. An appointment is
    # never part of a plan.
    if has_moved_trips and event.task is None:
        from_thread.run(request_exact_routes, db, settings.dev_user_id, providers, utcnow())
    db.refresh(event)
    return to_event_read(event, event.task, utcnow())


@router.delete("/{event_id}", status_code=204)
def delete_event(event_id: int, db: Session = Depends(get_db)):
    event = db.get(ScheduledEvent, event_id)
    if event is None or event.user_id != settings.dev_user_id:
        raise HTTPException(status_code=404, detail="Event not found")

    task = event.task
    delete_trips(db, event.id)
    db.delete(event)
    if task is not None:
        now = utcnow()
        others = [session_status(e, now) for e in task.scheduled_events if e.id != event_id]
        task.status = TaskProgress.status_after_removing_session(task.status, others)
    db.commit()
    return None
