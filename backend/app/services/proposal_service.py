"""Saves suggested plans and applies the one the user approves."""

import logging
from datetime import datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.scheduling.deadline_report import DeadlineReport
from app.core.scheduling.plan_diff import PlanDiff
from app.core.scheduling.plan_options import PlanOptions
from app.core.scheduling.plan_score import PlanScorer
from app.core.scheduling.progress import SessionState
from app.core.scheduling.rescheduler import Rescheduler
from app.core.scheduling.types import CurrentSession, PlannedSession, PlanOption, PlanRequest
from app.core.scheduling.validator import PlanValidator
from app.core.transport.travel_time import Reserve
from app.models.proposal import Proposal
from app.models.scheduled_event import ScheduledEvent
from app.models.task import Task
from app.models.user_preference import UserPreference
from app.schemas.proposal import (
    ProposalOption,
    ProposalRead,
    ProposedChange,
    ProposedDeadline,
    ProposedLeftover,
    ProposedLongerDays,
    ProposedTrip,
    TimeSpan,
)
from app.services.planning_service import (
    add_session,
    load_calendar,
    refresh_task_status,
    reserve_for,
)
from app.services.travel_service import delete_trips, sync_trips

logger = logging.getLogger(__name__)


class NothingToPlanError(ValueError):
    pass


class InvalidPlanError(RuntimeError):
    """The scheduler broke one of its own rules. A bug, not the user's mistake."""


class ProposalNotFoundError(LookupError):
    pass


class ProposalConflictError(Exception):
    """The proposal can no longer be used."""


def _span(times: CurrentSession | PlannedSession | None) -> TimeSpan | None:
    return TimeSpan(start=times.start, end=times.end) if times else None


def _trips(times: PlannedSession | None, reserve: Reserve) -> list[ProposedTrip]:
    if times is None or not reserve.minutes:
        return []
    length = timedelta(minutes=reserve.minutes)
    return [
        ProposedTrip(
            direction="there", start=times.start - length, end=times.start, source=reserve.source
        ),
        ProposedTrip(
            direction="back", start=times.end, end=times.end + length, source=reserve.source
        ),
    ]


def _to_option(
    db: Session,
    request: PlanRequest,
    released: tuple[CurrentSession, ...],
    option: PlanOption,
    recommended: bool,
) -> ProposalOption:
    titles = {task.id: task.title for task in request.tasks}
    longer = option.longer_days
    return ProposalOption(
        id=option.kind,
        recommended=recommended,
        changes=[
            ProposedChange(
                type=change.type,
                event_id=change.before.event_id if change.before else None,
                task_id=change.task_id,
                title=titles[change.task_id],
                before=_span(change.before),
                after=_span(change.after),
                trips=_trips(change.after, reserve_for(db.get(Task, change.task_id))),
            )
            for change in PlanDiff.build(released, option.plan)
        ],
        deadlines=[
            ProposedDeadline(
                task_id=outlook.task_id,
                title=titles[outlook.task_id],
                status=outlook.status,
                deadline=outlook.deadline,
                missing_minutes=outlook.missing_minutes,
                spare_minutes=outlook.spare_minutes,
            )
            for outlook in DeadlineReport.build(request, option.plan)
        ],
        unscheduled=[
            ProposedLeftover(
                task_id=entry.task_id,
                title=titles[entry.task_id],
                minutes=entry.minutes,
                reason=entry.reason,
            )
            for entry in option.plan.unscheduled
        ],
        longer_days=ProposedLongerDays(
            extra_minutes_per_day=longer.extra_minutes, until=longer.until
        )
        if longer
        else None,
        comfort_percent=round(PlanScorer.score(request, option.plan).percent),
    )


def to_proposal_read(proposal: Proposal) -> ProposalRead:
    return ProposalRead(
        id=proposal.id,
        status=proposal.status,
        trigger=proposal.trigger,
        created_at=proposal.created_at,
        approved_option_id=proposal.approved_option_id,
        options=proposal.options_json,
    )


def preview_plan(
    db: Session,
    user_id: int,
    preference: UserPreference,
    now: datetime,
    moving: int | None = None,
) -> Proposal:
    """Suggests a plan for the work without a place. The calendar stays as it
    is. `moving` is an event that has to go somewhere else."""
    calendar = load_calendar(db, user_id, preference, now, moving)
    must_move = frozenset() if moving is None else frozenset({moving})
    replan = Rescheduler.release(calendar.request, calendar.current, must_move)
    if not replan.request.tasks:
        raise NothingToPlanError("There are no tasks waiting to be planned")

    if calendar.has_missed_work:
        trigger = "missed_session"
    elif calendar.current or replan.released:
        trigger = "plan_changed"
    else:
        trigger = "first_plan"
    options = PlanOptions.build(replan.request)
    return save_proposal(
        db, user_id, trigger, replan.request, replan.released, options, calendar.version, now
    )


def save_proposal(
    db: Session,
    user_id: int,
    trigger: str,
    request: PlanRequest,
    released: tuple[CurrentSession, ...],
    options: tuple[PlanOption, ...],
    version: str,
    now: datetime,
) -> Proposal:
    """Checks the options and stores them for the user to answer."""
    broken = PlanValidator.validate_options(request, options)
    if broken:
        logger.error("Plan refused: %s", "; ".join(problem.message for problem in broken))
        raise InvalidPlanError("The suggested plan broke a scheduling rule, so it was not saved")
    # A choice about one session is always the user's, even if only one is left.
    recommended = len(options) == 1 and trigger != "session"
    proposal = Proposal(
        user_id=user_id,
        trigger=trigger,
        options_json=[
            _to_option(db, request, released, option, recommended).model_dump(mode="json")
            for option in options
        ],
        base_version=version,
        created_at=now,
    )
    # A newer suggestion replaces any the user hasn't answered.
    db.execute(
        update(Proposal)
        .where(Proposal.user_id == user_id, Proposal.status == "pending")
        .values(status="expired")
    )
    db.add(proposal)
    db.commit()
    db.refresh(proposal)
    return proposal


def get_proposal(db: Session, user_id: int, proposal_id: int) -> Proposal:
    proposal = db.scalar(
        select(Proposal).where(Proposal.id == proposal_id, Proposal.user_id == user_id)
    )
    if proposal is None:
        raise ProposalNotFoundError("Proposal not found")
    return proposal


def approve_proposal(
    db: Session,
    user_id: int,
    proposal_id: int,
    option_id: str,
    preference: UserPreference,
    now: datetime,
) -> Proposal:
    proposal = get_proposal(db, user_id, proposal_id)
    options = to_proposal_read(proposal).options
    option = next((o for o in options if o.id == option_id), None)
    if option is None:
        raise ProposalNotFoundError(f"This proposal has no option '{option_id}'")

    # Claimed first, so that approving twice can't add everything twice.
    _answer(db, proposal, "approved", option_id)
    try:
        calendar = load_calendar(db, user_id, preference, now)
        starts = [change.after.start for change in option.changes if change.after]
        is_late = any(not SessionState.can_still_plan(start, now) for start in starts)
        if calendar.version != proposal.base_version or is_late:
            raise ProposalConflictError("The calendar has changed since. Ask for a new plan.")
        for change in option.changes:
            _apply(db, user_id, change, preference)
        db.flush()
        for task_id in {change.task_id for change in option.changes}:
            task = db.get(Task, task_id)
            db.refresh(task, ["scheduled_events"])
            refresh_task_status(task, now)
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(proposal)
    return proposal


def _apply(
    db: Session, user_id: int, change: ProposedChange, preference: UserPreference
) -> None:
    if change.event_id is None:
        session = PlannedSession(change.task_id, change.after.start, change.after.end)
        event = add_session(db, user_id, session)
        db.flush()
        sync_trips(db, event, preference)
        return
    event = db.get(ScheduledEvent, change.event_id)
    if change.after is None:
        delete_trips(db, event.id)
        db.delete(event)
        return
    event.start_time, event.end_time = change.after.start, change.after.end
    # It may have been started before the user decided to move it.
    event.status = "planned"
    sync_trips(db, event, preference)


def reject_proposal(db: Session, user_id: int, proposal_id: int) -> Proposal:
    proposal = get_proposal(db, user_id, proposal_id)
    _answer(db, proposal, "rejected")
    db.commit()
    db.refresh(proposal)
    return proposal


def _answer(db: Session, proposal: Proposal, status: str, option_id: str | None = None) -> None:
    """Records the decision, once."""
    changed = db.execute(
        update(Proposal)
        .where(Proposal.id == proposal.id, Proposal.status == "pending")
        .values(status=status, approved_option_id=option_id)
        .execution_options(synchronize_session=False)
    )
    if changed.rowcount == 0:
        db.rollback()
        raise ProposalConflictError(f"This proposal is already {proposal.status}")
