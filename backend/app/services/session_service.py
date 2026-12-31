"""Records what happened to planned sessions and offers choices for them."""

from datetime import datetime

from sqlalchemy.orm import Session

from app.core.scheduling.progress import SessionState
from app.core.scheduling.rescheduler import Rescheduler
from app.core.scheduling.session_choices import SessionChoices
from app.models.proposal import Proposal
from app.models.scheduled_event import ScheduledEvent
from app.models.user_preference import UserPreference
from app.schemas.session import CheckIn, CheckInResult
from app.services.event_service import to_event_read
from app.services.planning_service import (
    load_calendar,
    refresh_task_status,
    session_status,
    waiting_minutes,
)
from app.services.proposal_service import NothingToPlanError, preview_plan, save_proposal


class SessionNotFoundError(LookupError):
    pass


class SessionConflictError(Exception):
    """Doesn't make sense for this session right now."""


def _get_session(db: Session, user_id: int, event_id: int) -> ScheduledEvent:
    event = db.get(ScheduledEvent, event_id)
    if event is None or event.user_id != user_id:
        raise SessionNotFoundError("Event not found")
    if event.task is None:
        raise SessionConflictError("Only sessions of work on a task can be tracked")
    return event


# TODO(app notifications): the app should notify the user when a session starts,
# at the halfway point (`needs_check_in`), and once it counts as missed. The
# times follow from the event itself, so the app can schedule them locally and
# has to do so again whenever events change.
def start_session(db: Session, user_id: int, event_id: int, now: datetime) -> ScheduledEvent:
    event = _get_session(db, user_id, event_id)
    status = session_status(event, now)
    if not SessionState.can_start(status, event.start_time, now):
        raise SessionConflictError(f"This session can't be started now; it is {status}")
    event.status = "in_progress"
    db.commit()
    db.refresh(event)
    return event


def check_in(
    db: Session, user_id: int, event_id: int, answer: CheckIn, now: datetime
) -> CheckInResult:
    event = _get_session(db, user_id, event_id)
    if answer.outcome != "done" and now < event.start_time:
        raise SessionConflictError("This session hasn't started yet")
    result = SessionState.outcome(
        answer.outcome, event.start_time, event.end_time, answer.completed_minutes
    )
    event.status = result.status
    event.completed_minutes = result.completed_minutes
    event.outcome_source = "user"
    refresh_task_status(event.task, now)
    db.commit()
    db.refresh(event)
    return CheckInResult(
        event=to_event_read(event, event.task, now),
        task_status=event.task.status,
        waiting_minutes=waiting_minutes(event.task, now),
    )


def reschedule_options(
    db: Session, user_id: int, event_id: int, preference: UserPreference, now: datetime
) -> Proposal:
    """Choices for one session that leave all others in place. If there are
    none, a new plan that may move others."""
    event = _get_session(db, user_id, event_id)
    calendar = load_calendar(db, user_id, preference, now, moving=event_id)
    task = next((t for t in calendar.request.tasks if t.id == event.task_id), None)
    if event.status == "completed" or task is None:
        raise SessionConflictError("This session is already done")

    moving = tuple(s for s in calendar.current if s.event_id == event_id)
    others = [s for s in calendar.current if s.event_id != event_id]
    if moving:
        minutes = moving[0].minutes
    else:
        length = SessionState.minutes(event.start_time, event.end_time)
        minutes = min(task.remaining_minutes, length - event.completed_minutes)
    if minutes <= 0:
        raise NothingToPlanError("The work of this session already has a new place")

    request = Rescheduler.keep_all(calendar.request, others).request.model_copy(
        update={"tasks": (task.model_copy(update={"remaining_minutes": minutes}),)}
    )
    options = SessionChoices.build(request)
    if not options:
        return preview_plan(db, user_id, preference, now, moving=event_id)
    return save_proposal(
        db, user_id, "session", request, moving, options, calendar.version, now
    )
