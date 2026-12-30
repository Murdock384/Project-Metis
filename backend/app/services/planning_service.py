"""Bridges stored rows and the solver's plain-data types, so the task endpoint
and the assistant schedule under exactly the same rules."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.scheduled_event import ScheduledEvent
from app.models.user_preference import UserPreference
from app.services.scheduler_service import BusyBlock, SchedulerPreferences


def load_busy_blocks(db: Session, user_id: int) -> list[BusyBlock]:
    events = db.scalars(select(ScheduledEvent).where(ScheduledEvent.user_id == user_id)).all()
    return [BusyBlock(start_time=e.start_time, end_time=e.end_time) for e in events]


def to_scheduler_preferences(preference: UserPreference) -> SchedulerPreferences:
    return SchedulerPreferences(
        work_start_hour=preference.work_start_hour,
        work_end_hour=preference.work_end_hour,
        horizon_days=preference.horizon_days,
        slot_minutes=preference.slot_minutes,
        peak_focus_start_hour=preference.peak_focus_start_hour,
        peak_focus_end_hour=preference.peak_focus_end_hour,
        min_break_minutes=preference.min_break_minutes,
        max_daily_task_minutes=preference.max_daily_task_minutes,
        preferred_categories=list(preference.preferred_categories or []),
        disliked_categories=list(preference.disliked_categories or []),
    )
