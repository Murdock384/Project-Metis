"""Fills the database with a sample week, for trying things out by hand."""

from datetime import datetime

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.models.proposal import Proposal
from app.models.scheduled_event import ScheduledEvent
from app.models.task import Task
from app.models.user_preference import UserPreference
from app.services.planning_service import refresh_task_status
from evaluation.scenarios import read_scenario


def seed_scenario(
    db: Session, user_id: int, name: str, preference: UserPreference
) -> datetime:
    """Replaces the user's tasks, calendar and proposals. Returns the moment
    the scenario takes place."""
    scenario = read_scenario(name)
    for key, value in scenario.preferences.model_dump(exclude_none=True).items():
        column = "max_daily_task_minutes" if key == "max_daily_minutes" else key
        setattr(preference, column, sorted(value) if isinstance(value, frozenset) else value)
    tz = scenario.tz

    db.execute(delete(Proposal).where(Proposal.user_id == user_id))
    # One by one, so that trips and their routes go too.
    for model in (ScheduledEvent, Task):
        for row in db.query(model).filter(model.user_id == user_id):
            db.delete(row)
        db.flush()

    tasks = {}
    for item in scenario.tasks:
        values = item.model_dump(
            exclude={"minutes", "importance", "deadline", "earliest_start", "travel_minutes"}
        )
        tasks[item.title] = Task(
            user_id=user_id,
            urgency=item.importance,
            travel_minutes=item.travel_minutes or None,
            travel_source="user" if item.travel_minutes else None,
            estimated_minutes=item.minutes,
            deadline=item.deadline and item.deadline.replace(tzinfo=tz),
            earliest_start=item.earliest_start and item.earliest_start.replace(tzinfo=tz),
            **values,
        )
    db.add_all(tasks.values())
    for block in scenario.calendar:
        db.add(
            ScheduledEvent(
                user_id=user_id,
                title=block.title,
                event_type="commitment",
                category="exam" if block.is_exam else None,
                start_time=block.start.replace(tzinfo=tz),
                end_time=block.end.replace(tzinfo=tz),
                source="manual",
                pinned=True,
            )
        )
    for session in scenario.current:
        db.add(
            ScheduledEvent(
                user_id=user_id,
                task=tasks[session.task],
                title=session.task,
                event_type="task",
                start_time=session.start.replace(tzinfo=tz),
                end_time=session.end.replace(tzinfo=tz),
            )
        )
    now = scenario.now.replace(tzinfo=tz)
    db.flush()
    for task in tasks.values():
        refresh_task_status(task, now)
    db.commit()
    return now
