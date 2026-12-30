"""Saves suggested plans and applies the one the user approves."""

import hashlib
import json
import logging
from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.scheduling.deadline_report import DeadlineReport
from app.core.scheduling.plan_options import PlanOptions
from app.core.scheduling.plan_score import PlanScorer
from app.core.scheduling.types import PlannedSession, PlanOption, PlanRequest
from app.core.scheduling.validator import PlanValidator
from app.models.proposal import Proposal
from app.models.user_preference import UserPreference
from app.schemas.proposal import (
    ProposalOption,
    ProposalRead,
    ProposedChange,
    ProposedDeadline,
    ProposedLeftover,
    ProposedLongerDays,
    TimeSpan,
)
from app.services.planning_service import load_plan_request, save_sessions

logger = logging.getLogger(__name__)


class NothingToPlanError(ValueError):
    pass


class InvalidPlanError(RuntimeError):
    """The scheduler broke one of its own rules. A bug, not the user's mistake."""


class ProposalNotFoundError(LookupError):
    pass


class ProposalConflictError(Exception):
    """The proposal can no longer be used."""


def _version(request: PlanRequest) -> str:
    """Changes whenever the tasks, calendar or preferences do. Time passing
    alone doesn't count."""
    content = request.model_dump(mode="json", exclude={"now", "preferences"})
    preferences = request.preferences.model_dump(mode="json")
    # Sets have no fixed order.
    preferences = {k: sorted(v) if isinstance(v, list) else v for k, v in preferences.items()}
    text = json.dumps([content, preferences], sort_keys=True)
    return hashlib.sha256(text.encode()).hexdigest()


def _to_option(request: PlanRequest, option: PlanOption, recommended: bool) -> ProposalOption:
    titles = {task.id: task.title for task in request.tasks}
    longer = option.longer_days
    return ProposalOption(
        id=option.kind,
        recommended=recommended,
        changes=[
            ProposedChange(
                type="added",
                task_id=session.task_id,
                title=titles[session.task_id],
                after=TimeSpan(start=session.start, end=session.end),
            )
            for session in option.plan.sessions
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
    db: Session, user_id: int, preference: UserPreference, now: datetime
) -> Proposal:
    """Suggests a plan for the pending tasks. The calendar stays as it is."""
    request = load_plan_request(db, user_id, preference, now)
    if not any(task.remaining_minutes for task in request.tasks):
        raise NothingToPlanError("There are no tasks waiting to be planned")

    options = PlanOptions.build(request)
    broken = PlanValidator.validate_options(request, options)
    if broken:
        logger.error("Plan refused: %s", "; ".join(problem.message for problem in broken))
        raise InvalidPlanError("The suggested plan broke a scheduling rule, so it was not saved")
    only_one = len(options) == 1
    proposal = Proposal(
        user_id=user_id,
        trigger="first_plan",
        options_json=[
            _to_option(request, option, recommended=only_one).model_dump(mode="json")
            for option in options
        ],
        base_version=_version(request),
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
        request = load_plan_request(db, user_id, preference, now)
        starts = [change.after.start for change in option.changes if change.after]
        if _version(request) != proposal.base_version or min(starts, default=now) < now:
            raise ProposalConflictError("The calendar has changed since. Ask for a new plan.")
        sessions = [
            PlannedSession(change.task_id, change.after.start, change.after.end)
            for change in option.changes
        ]
        save_sessions(db, user_id, sessions, {entry.task_id for entry in option.unscheduled})
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(proposal)
    return proposal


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
