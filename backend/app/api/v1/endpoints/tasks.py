from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.endpoints.preferences import get_or_create_preference
from app.clock import utcnow
from app.core.config import settings
from app.db.base import get_db
from app.models.task import Task
from app.schemas.event import ScheduleRunResult
from app.schemas.task import TaskCreate, TaskRead, TaskUpdate, coherence_error
from app.services.event_service import to_event_read
from app.services.planning_service import schedule_pending_tasks
from app.services.travel_service import delete_trips

router = APIRouter(prefix="/tasks", tags=["tasks"])


@router.post("", response_model=TaskRead, status_code=201)
def create_task(payload: TaskCreate, db: Session = Depends(get_db)):
    source = None if payload.travel_minutes is None else "user"
    task = Task(user_id=settings.dev_user_id, travel_source=source, **payload.model_dump())
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


@router.get("", response_model=list[TaskRead])
def list_tasks(status: str | None = None, db: Session = Depends(get_db)):
    stmt = select(Task).where(Task.user_id == settings.dev_user_id)
    if status:
        stmt = stmt.where(Task.status == status)
    stmt = stmt.order_by(Task.created_at.desc())
    return db.scalars(stmt).all()


@router.patch("/{task_id}", response_model=TaskRead)
def update_task(task_id: int, payload: TaskUpdate, db: Session = Depends(get_db)):
    task = db.get(Task, task_id)
    if task is None or task.user_id != settings.dev_user_id:
        raise HTTPException(status_code=404, detail="Task not found")
    updates = payload.model_dump(exclude_unset=True)
    paired = ("min_session_minutes", "max_session_minutes", "deadline", "earliest_start")
    merged = {field: updates.get(field, getattr(task, field)) for field in paired}
    error = coherence_error(merged)
    if error is not None:
        raise HTTPException(status_code=422, detail=error)

    if "travel_minutes" in updates:
        task.travel_source = None if updates["travel_minutes"] is None else "user"
    elif "location" in updates and task.travel_source == "google":
        # The estimate was for the old place.
        task.travel_minutes = task.travel_source = None
    for field, value in updates.items():
        setattr(task, field, value)
    db.commit()
    db.refresh(task)
    return task


@router.delete("/{task_id}", status_code=204)
def delete_task(task_id: int, db: Session = Depends(get_db)):
    task = db.get(Task, task_id)
    if task is None or task.user_id != settings.dev_user_id:
        raise HTTPException(status_code=404, detail="Task not found")
    for event in task.scheduled_events:
        delete_trips(db, event.id)
    db.delete(task)
    db.commit()
    return None


@router.post("/schedule", response_model=ScheduleRunResult)
def run_scheduler(db: Session = Depends(get_db)):
    """Schedule all pending tasks for the dev user around the existing calendar."""
    now = utcnow()
    events, scheduled_count, skipped_count = schedule_pending_tasks(
        db, settings.dev_user_id, get_or_create_preference(db), now
    )
    return ScheduleRunResult(
        scheduled_count=scheduled_count,
        skipped_count=skipped_count,
        events=[to_event_read(event, event.task, now) for event in events],
    )
