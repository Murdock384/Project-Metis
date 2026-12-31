"""Application service for previewing, persisting, and refreshing journeys.

Loads and saves; the decisions are made in `app/core/`. Route providers are
passed in by the caller.
"""

from collections.abc import Mapping
from datetime import datetime
from uuid import NAMESPACE_URL, uuid5

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.scheduling.overlap import OverlapRule
from app.core.transport.route_scorer import RouteScorer
from app.core.transport.trip_timing import TripTiming
from app.models.scheduled_event import ScheduledEvent
from app.models.transport_schedule import TransportRouteRevision, TransportSchedule
from app.schemas.transport_models import (
    LocationInput,
    RefreshReason,
    RoutePlan,
    RouteStep,
    TransportEventRequest,
    TransportProvider,
)
from app.services.routing.base import RouteCalculationRequest, RouteProvider

Providers = Mapping[TransportProvider, RouteProvider]


class TransportConflictError(Exception):
    pass


def _target_arrival_time(
    db: Session, user_id: int, requested: TransportEventRequest
) -> datetime:
    if requested.target_event_id is None:
        return requested.arrival_time
    target = db.get(ScheduledEvent, requested.target_event_id)
    if target is None or target.user_id != user_id:
        raise LookupError("Target event not found")
    # A linked destination event is authoritative: when it moves, refreshes
    # automatically retain the user's intent to get there for its start.
    return target.start_time


async def preview_transport(
    db: Session,
    user_id: int,
    request: TransportEventRequest,
    providers: Providers,
    *,
    departure_time: datetime | None = None,
    origin_override: LocationInput | None = None,
    revision: int = 1,
) -> RoutePlan:
    if request.transport_mode.value != "transit" and departure_time is None:
        raise ValueError("Arrival-by planning is currently supported only for transit")
    desired_arrival = _target_arrival_time(db, user_id, request)
    routing_arrival = TripTiming.routing_arrival(
        desired_arrival, request.destination_buffer_minutes
    )
    calculation = RouteCalculationRequest(
        origin=origin_override or request.starting_location,
        destination=request.destination_location,
        travel_mode=request.transport_mode,
        requested_arrival_time=desired_arrival,
        routing_arrival_time=None if departure_time else routing_arrival,
        departure_time=departure_time,
        safety_buffer_minutes=request.safety_buffer_minutes,
        compute_alternatives=request.compute_alternatives,
        revision=revision,
    )
    candidates = await providers[request.provider].calculate_route(calculation)
    return RouteScorer.best(candidates)


def trip_title(destination: LocationInput) -> str:
    return f"Travel to {destination.label or destination.address or 'destination'}"[:200]


def ensure_no_conflict(
    db: Session,
    user_id: int,
    plan: RoutePlan,
    *,
    excluded_event_id: int | None = None,
) -> None:
    statement = select(ScheduledEvent).where(
        ScheduledEvent.user_id == user_id, ScheduledEvent.status != "missed"
    )
    if excluded_event_id is not None:
        statement = statement.where(ScheduledEvent.id != excluded_event_id)
    taken = [(event.start_time, event.end_time) for event in db.scalars(statement)]
    if OverlapRule.collides(plan.safe_leave_time, plan.estimated_arrival_time, taken):
        raise TransportConflictError("The transport plan overlaps an existing calendar event")


def _steps_json(plan: RoutePlan) -> list[dict]:
    return [step.model_dump(mode="json") for step in plan.steps]


def write_plan(schedule: TransportSchedule, plan: RoutePlan) -> None:
    schedule.current_revision = plan.revision
    schedule.generated_at = plan.generated_at
    schedule.valid_until = plan.valid_until
    schedule.route_departure_time = plan.route_departure_time
    schedule.safe_leave_time = plan.safe_leave_time
    schedule.estimated_arrival_time = plan.estimated_arrival_time
    schedule.duration_minutes = plan.duration_minutes
    schedule.distance_meters = plan.distance_meters
    schedule.transfer_count = plan.transfer_count
    schedule.summary = plan.summary
    schedule.navigation_url = str(plan.navigation_url) if plan.navigation_url else None
    schedule.route_steps_json = _steps_json(plan)


def add_revision(schedule: TransportSchedule, plan: RoutePlan, reason: str) -> None:
    for revision in schedule.revisions:
        revision.selected = False
    schedule.revisions.append(
        TransportRouteRevision(
            revision=plan.revision,
            refresh_reason=reason,
            generated_at=plan.generated_at,
            route_departure_time=plan.route_departure_time,
            safe_leave_time=plan.safe_leave_time,
            estimated_arrival_time=plan.estimated_arrival_time,
            summary=plan.summary,
            route_steps_json=_steps_json(plan),
            selected=True,
        )
    )


async def create_transport_event(
    db: Session, user_id: int, request: TransportEventRequest, providers: Providers
) -> tuple[ScheduledEvent, RoutePlan]:
    plan = await preview_transport(db, user_id, request, providers)
    ensure_no_conflict(db, user_id, plan)

    event = ScheduledEvent(
        user_id=user_id,
        task_id=None,
        title=trip_title(request.destination_location),
        event_type="transport",
        source="transport",
        pinned=True,
        location=request.destination_location.model_dump(mode="json"),
        start_time=plan.safe_leave_time,
        end_time=plan.estimated_arrival_time,
    )
    try:
        db.add(event)
        db.flush()

        schedule = TransportSchedule(
            scheduled_event_id=event.id,
            target_event_id=request.target_event_id,
            user_id=user_id,
            provider=request.provider.value,
            transport_mode=request.transport_mode.value,
            origin_json=request.starting_location.model_dump(mode="json"),
            destination_json=request.destination_location.model_dump(mode="json"),
            requested_arrival_time=_target_arrival_time(db, user_id, request),
            destination_buffer_minutes=request.destination_buffer_minutes,
            safety_buffer_minutes=request.safety_buffer_minutes,
        )
        write_plan(schedule, plan)
        db.add(schedule)
        db.flush()
        add_revision(schedule, plan, "initial")
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(event)
    return event, plan


def request_from_schedule(schedule: TransportSchedule) -> TransportEventRequest:
    return TransportEventRequest(
        starting_location=LocationInput.model_validate(schedule.origin_json),
        destination_location=LocationInput.model_validate(schedule.destination_json),
        arrival_time=schedule.requested_arrival_time,
        transport_mode=schedule.transport_mode,
        provider=schedule.provider,
        # A trip home doesn't have to arrive at the start of its session.
        target_event_id=None if schedule.direction == "back" else schedule.target_event_id,
        safety_buffer_minutes=schedule.safety_buffer_minutes,
        destination_buffer_minutes=schedule.destination_buffer_minutes,
    )


def departure_of(db: Session, schedule: TransportSchedule) -> datetime | None:
    """A trip home leaves when the activity ends; other trips arrive on time."""
    if schedule.direction != "back":
        return None
    return db.get(ScheduledEvent, schedule.target_event_id).end_time


def get_transport_event(
    db: Session, user_id: int, event_id: int
) -> tuple[ScheduledEvent, RoutePlan]:
    event = db.get(ScheduledEvent, event_id)
    if event is None or event.user_id != user_id or event.transport_schedule is None:
        raise LookupError("Transport event not found")
    return event, _plan_from_schedule(event.transport_schedule)


async def refresh_transport_event(
    db: Session,
    user_id: int,
    event_id: int,
    providers: Providers,
    *,
    reason: RefreshReason,
    current_location: LocationInput | None,
    now: datetime,
) -> tuple[ScheduledEvent, RoutePlan, RoutePlan]:
    event, previous = get_transport_event(db, user_id, event_id)
    schedule = event.transport_schedule
    request = request_from_schedule(schedule)

    is_late = TripTiming.must_leave_now(reason, now, schedule.safe_leave_time)
    plan = await preview_transport(
        db,
        user_id,
        request,
        providers,
        departure_time=now if is_late else departure_of(db, schedule),
        origin_override=current_location,
        revision=schedule.current_revision + 1,
    )
    ensure_no_conflict(db, user_id, plan, excluded_event_id=event.id)

    try:
        event.start_time = plan.safe_leave_time
        event.end_time = plan.estimated_arrival_time
        schedule.status = "planned"
        write_plan(schedule, plan)
        add_revision(schedule, plan, reason.value)
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(event)
    return event, previous, plan


def _plan_from_schedule(schedule: TransportSchedule) -> RoutePlan:
    """Rebuild the selected normalized plan from persisted provider-neutral data."""
    return RoutePlan(
        plan_id=uuid5(
            NAMESPACE_URL, f"transport:{schedule.id}:revision:{schedule.current_revision}"
        ),
        revision=schedule.current_revision,
        provider=schedule.provider,
        generated_at=schedule.generated_at,
        valid_until=schedule.valid_until,
        route_departure_time=schedule.route_departure_time,
        safe_leave_time=schedule.safe_leave_time,
        estimated_arrival_time=schedule.estimated_arrival_time,
        requested_arrival_time=schedule.requested_arrival_time,
        duration_minutes=schedule.duration_minutes,
        distance_meters=schedule.distance_meters,
        transfer_count=schedule.transfer_count,
        summary=schedule.summary,
        steps=[RouteStep.model_validate(step) for step in schedule.route_steps_json],
        navigation_url=schedule.navigation_url,
        projected_late_by_minutes=TripTiming.late_by_minutes(
            schedule.estimated_arrival_time, schedule.requested_arrival_time
        ),
    )
