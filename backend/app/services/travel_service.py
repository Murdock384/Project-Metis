"""Keeps the trips around planned sessions in step with them.

A trip starts as reserved time. The exact route replaces it once the session
has its final place.
"""

import logging
from datetime import datetime, timedelta
from uuid import uuid4

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.transport.travel_time import TravelTime
from app.models.scheduled_event import ScheduledEvent
from app.models.task import Task
from app.models.transport_schedule import TransportSchedule
from app.models.user_preference import UserPreference
from app.schemas.location import LocationInput
from app.schemas.transport_models import RoutePlan, TransportEventRequest, TransportProvider
from app.services.planning_service import reserve_for
from app.services.routing.base import RouteProviderError
from app.services.transport_service import (
    Providers,
    TransportConflictError,
    add_revision,
    departure_of,
    ensure_no_conflict,
    preview_transport,
    request_from_schedule,
    trip_title,
    write_plan,
)

logger = logging.getLogger(__name__)

THERE, BACK = "there", "back"


def trips_of(db: Session, event_id: int) -> list[ScheduledEvent]:
    """The trips Metis planned around this session."""
    return list(
        db.scalars(
            select(ScheduledEvent)
            .join(TransportSchedule, TransportSchedule.scheduled_event_id == ScheduledEvent.id)
            .where(
                TransportSchedule.target_event_id == event_id,
                TransportSchedule.direction.is_not(None),
            )
            .order_by(ScheduledEvent.start_time)
        )
    )


async def estimate_missing(
    db: Session, user_id: int, preference: UserPreference, providers: Providers, now: datetime
) -> None:
    """One route request per task with a place but no travel time yet. Without
    an answer the assumed time is used, so planning never depends on it."""
    if preference.home_location is None:
        return
    tasks = db.scalars(
        select(Task).where(
            Task.user_id == user_id,
            Task.status != "done",
            Task.location.is_not(None),
            Task.travel_minutes.is_(None),
        )
    ).all()
    arrival = TravelTime.typical_arrival(now, preference.tz)
    for task in tasks:
        request = TransportEventRequest(
            starting_location=LocationInput.model_validate(preference.home_location),
            destination_location=LocationInput.model_validate(task.location),
            arrival_time=arrival,
        )
        try:
            plan = await preview_transport(db, user_id, request, providers)
        except RouteProviderError as error:
            logger.warning("No travel estimate for task %s: %s", task.id, error)
            continue
        task.travel_minutes = TravelTime.from_route(plan.safe_leave_time, arrival)
        task.travel_source = "google"
    db.commit()


def forget_estimates(db: Session, user_id: int) -> None:
    """They were made from the old home. The caller commits."""
    db.execute(
        update(Task)
        .where(Task.user_id == user_id, Task.travel_source == "google")
        .values(travel_minutes=None, travel_source=None)
    )


def sync_trips(db: Session, event: ScheduledEvent, preference: UserPreference) -> None:
    """Puts reserved trips right around a session or an appointment. The caller
    commits."""
    if event.task:
        minutes = reserve_for(event.task).minutes
    else:
        minutes = TravelTime.reserve(event.location is not None, None, None).minutes
    delete_trips(db, event.id)
    # Without a home there is no route to ask for; the time is still kept free.
    if not minutes or preference.home_location is None or event.location is None:
        return
    length = timedelta(minutes=minutes)
    home, place = preference.home_location, event.location
    for direction, origin, destination, start in (
        (THERE, home, place, event.start_time - length),
        (BACK, place, home, event.end_time),
    ):
        plan = _reserved_plan(start, start + length)
        trip = ScheduledEvent(
            user_id=event.user_id,
            title="Travel home"
            if direction == BACK
            else trip_title(LocationInput.model_validate(destination)),
            event_type="transport",
            source="transport",
            pinned=True,
            location=destination,
            start_time=start,
            end_time=start + length,
        )
        trip.transport_schedule = TransportSchedule(
            target_event_id=event.id,
            user_id=event.user_id,
            direction=direction,
            provider=TransportProvider.GOOGLE.value,
            status="estimated",
            origin_json=origin,
            destination_json=destination,
            requested_arrival_time=start + length,
            destination_buffer_minutes=5 if direction == THERE else 0,
            safety_buffer_minutes=10 if direction == THERE else 0,
        )
        write_plan(trip.transport_schedule, plan)
        add_revision(trip.transport_schedule, plan, "reserved")
        db.add(trip)


def delete_trips(db: Session, event_id: int) -> None:
    for trip in trips_of(db, event_id):
        db.delete(trip)
    db.flush()


async def request_exact_routes(
    db: Session, user_id: int, providers: Providers, now: datetime
) -> None:
    """Replaces reserved trips with real routes where they fit. A trip that
    can't be improved keeps its reserved time."""
    reserved = db.scalars(
        select(TransportSchedule)
        .join(ScheduledEvent, TransportSchedule.scheduled_event_id == ScheduledEvent.id)
        .where(
            TransportSchedule.user_id == user_id,
            TransportSchedule.status == "estimated",
            ScheduledEvent.start_time > now,
        )
        .order_by(ScheduledEvent.start_time)
    ).all()
    for schedule in reserved:
        trip = schedule.scheduled_event
        leaves_at = departure_of(db, schedule)
        try:
            plan = await preview_transport(
                db,
                user_id,
                request_from_schedule(schedule),
                providers,
                departure_time=leaves_at,
                revision=schedule.current_revision + 1,
            )
            ensure_no_conflict(db, user_id, plan, excluded_event_id=trip.id)
        except RouteProviderError as error:
            logger.warning("No exact route for trip %s: %s", trip.id, error)
            continue
        except TransportConflictError:
            schedule.status = "too_tight"
            db.commit()
            continue
        trip.start_time = leaves_at or plan.safe_leave_time
        trip.end_time = plan.estimated_arrival_time
        schedule.status = "planned"
        write_plan(schedule, plan)
        add_revision(schedule, plan, "initial")
        db.commit()


def _reserved_plan(start: datetime, end: datetime) -> RoutePlan:
    minutes = int((end - start).total_seconds() // 60)
    return RoutePlan(
        plan_id=uuid4(),
        revision=1,
        provider=TransportProvider.GOOGLE,
        generated_at=start,
        route_departure_time=start,
        safe_leave_time=start,
        estimated_arrival_time=end,
        requested_arrival_time=end,
        duration_minutes=minutes,
        summary=f"{minutes} min reserved; the exact route isn't known yet",
        steps=[],
    )
