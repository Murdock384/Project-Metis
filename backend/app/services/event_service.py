from app.models.scheduled_event import ScheduledEvent
from app.models.task import Task
from app.schemas.event import EventRead


def to_event_read(event: ScheduledEvent, task: Task | None = None) -> EventRead:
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
        status=event.status,
        completed_minutes=event.completed_minutes,
        outcome_source=event.outcome_source,
        calendar_event_id=event.calendar_event_id,
    )
