from datetime import datetime

from app.models.scheduled_event import ScheduledEvent
from app.models.task import Task
from app.schemas.event import EventRead, TripLink
from app.services.planning_service import session_status


def to_event_read(event: ScheduledEvent, task: Task | None, now: datetime) -> EventRead:
    status = session_status(event, now)
    schedule = event.transport_schedule
    was_assumed = status == "missed" and event.status != "missed"
    return EventRead(
        id=event.id,
        task_id=event.task_id,
        task_title=task.title if task else None,
        title=event.title,
        event_type=event.event_type,
        category=task.category if task else event.category,
        location=event.location,
        start_time=event.start_time,
        end_time=event.end_time,
        source=event.source,
        pinned=event.pinned,
        status=status,
        completed_minutes=event.completed_minutes,
        outcome_source="assumed" if was_assumed else event.outcome_source,
        calendar_event_id=event.calendar_event_id,
        trip=TripLink(
            session_id=schedule.target_event_id,
            direction=schedule.direction,
            status=schedule.status,
        )
        if schedule
        else None,
    )
