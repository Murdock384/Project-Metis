"""Finds times for the assistant's drafts and saves them once confirmed."""

from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.core.scheduling.draft_plan import DraftPlan
from app.core.scheduling.event_rules import EventRules
from app.core.scheduling.progress import SessionState
from app.core.scheduling.rescheduler import Rescheduler
from app.core.scheduling.types import FixedBlock, PlannedSession, PlanRequest, PlanTask
from app.models.scheduled_event import ScheduledEvent
from app.models.task import Task
from app.models.user_preference import UserPreference
from app.schemas.assistant import ConfirmDraft, Draft, PlannedDraft
from app.services.planning_service import add_session, load_calendar

IMPOSSIBLE_LIMITS = "Its deadline is before the moment it can start."


class ConfirmConflict(Exception):
    """The plan the user saw no longer fits the calendar."""


def _calendar(
    db: Session, user_id: int, preference: UserPreference, now: datetime
) -> PlanRequest:
    """Everything on the calendar as fixed time: the assistant moves nothing."""
    calendar = load_calendar(db, user_id, preference, now)
    return Rescheduler.keep_all(calendar.request, calendar.current).request


def _end(draft: Draft, start: datetime) -> datetime:
    return start + timedelta(minutes=draft.estimated_minutes)


def _has_impossible_limits(draft: Draft) -> bool:
    return bool(
        draft.fixed_start is None
        and draft.deadline
        and draft.earliest_start
        and draft.deadline <= draft.earliest_start
    )


def _plan_task(number: int, draft: Draft) -> PlanTask:
    return PlanTask(
        # Below every saved task's id, so the two are never confused.
        id=-1 - number,
        title=draft.title,
        remaining_minutes=draft.estimated_minutes,
        importance=draft.urgency,
        difficulty=draft.difficulty,
        deadline=draft.deadline,
        earliest_start=draft.earliest_start,
        preferred_time=draft.preferred_time,
        category=draft.category,
    )


def plan_drafts(
    db: Session, user_id: int, preference: UserPreference, drafts: list[Draft], now: datetime
) -> list[PlannedDraft]:
    """Propose a time for every draft without saving anything.

    Drafts with an exact time keep it and are only checked. The scheduler
    places the rest around them and the existing calendar.
    """
    calendar = _calendar(db, user_id, preference, now)
    tz = calendar.preferences.tz
    planned: dict[str, PlannedDraft] = {}

    fixed: list[FixedBlock] = []
    flexible: dict[int, Draft] = {}
    tasks: list[PlanTask] = []
    for number, draft in enumerate(drafts):
        if _has_impossible_limits(draft):
            planned[draft.id] = PlannedDraft(
                **draft.model_dump(), status="conflict", note=IMPOSSIBLE_LIMITS
            )
            continue
        if draft.fixed_start is None:
            task = _plan_task(number, draft)
            flexible[task.id] = draft
            tasks.append(task)
            continue
        start, end = draft.fixed_start, _end(draft, draft.fixed_start)
        clash = DraftPlan.clash(start, end, [*calendar.fixed, *fixed])
        note = None
        if start < now:
            note = "This time has already passed."
        elif clash is not None:
            begins, ends = clash.start.astimezone(tz), clash.end.astimezone(tz)
            note = f"Overlaps with {clash.title} ({begins:%H:%M}-{ends:%H:%M})."
        elif draft.deadline is not None and end > draft.deadline:
            note = "Finishes after its deadline."
        fixed.append(FixedBlock(title=draft.title, start=start, end=end))
        planned[draft.id] = PlannedDraft(
            **draft.model_dump(),
            start_time=start,
            end_time=end,
            status="conflict" if note else "placed",
            note=note,
        )

    plan = DraftPlan.place(calendar, tasks, fixed)
    for session in plan.sessions:
        draft = flexible[session.task_id]
        planned[draft.id] = PlannedDraft(
            **draft.model_dump(),
            start_time=session.start,
            end_time=session.end,
            status="placed",
        )
    for entry in plan.unscheduled:
        draft = flexible[entry.task_id]
        planned[draft.id] = PlannedDraft(
            **draft.model_dump(),
            status="unplaced",
            note=DraftPlan.unplaced_note(entry.reason, preference.horizon_days),
        )
    return [planned[draft.id] for draft in drafts]


def confirm_drafts(
    db: Session,
    user_id: int,
    preference: UserPreference,
    drafts: list[ConfirmDraft],
    now: datetime,
) -> tuple[list[ScheduledEvent], list[Task]]:
    """Save drafts at the times the user agreed to, all or nothing.

    Times are checked again because the calendar or the clock may have moved
    on since they were proposed.
    """
    taken = list(_calendar(db, user_id, preference, now).fixed)
    placements: list[tuple[ConfirmDraft, datetime | None]] = []
    for draft in drafts:
        start = draft.fixed_start or draft.start_time
        _check(draft, start, taken, now)
        if start is not None:
            taken.append(FixedBlock(title=draft.title, start=start, end=_end(draft, start)))
        placements.append((draft, start))

    events: list[ScheduledEvent] = []
    pending: list[Task] = []
    try:
        for draft, start in placements:
            if draft.fixed_start is not None:
                events.append(_add_commitment(db, user_id, draft, draft.fixed_start))
                continue
            task = _add_task(db, user_id, draft)
            if start is None:
                pending.append(task)
                continue
            task.status = "scheduled"
            session = PlannedSession(task.id, start, _end(draft, start))
            events.append(add_session(db, user_id, session))
        db.commit()
    except Exception:
        db.rollback()
        raise
    return events, pending


def _check(
    draft: ConfirmDraft, start: datetime | None, taken: list[FixedBlock], now: datetime
) -> None:
    if _has_impossible_limits(draft):
        raise ConfirmConflict(f"{draft.title}: {IMPOSSIBLE_LIMITS}")
    if start is None:
        return
    end = _end(draft, start)
    clash = DraftPlan.clash(start, end, taken)
    if not SessionState.can_still_plan(start, now):
        raise ConfirmConflict(f"The time for {draft.title} has already passed.")
    if clash is not None:
        raise ConfirmConflict(f"{draft.title} now overlaps with {clash.title}.")
    if draft.deadline is not None and end > draft.deadline:
        raise ConfirmConflict(f"{draft.title} would finish after its deadline.")
    if draft.fixed_start is None and draft.earliest_start and start < draft.earliest_start:
        raise ConfirmConflict(f"{draft.title} would start too early.")


def _add_commitment(
    db: Session, user_id: int, draft: ConfirmDraft, start: datetime
) -> ScheduledEvent:
    """An exact time is recorded like something the user adds by hand."""
    entry = EventRules.manual_entry(has_task=False)
    event = ScheduledEvent(
        user_id=user_id,
        title=draft.title,
        event_type=entry.event_type,
        category=draft.category,
        start_time=start,
        end_time=_end(draft, start),
        source=entry.source,
        pinned=entry.pinned,
    )
    db.add(event)
    return event


def _add_task(db: Session, user_id: int, draft: ConfirmDraft) -> Task:
    task = Task(
        user_id=user_id,
        title=draft.title,
        difficulty=draft.difficulty,
        urgency=draft.urgency,
        estimated_minutes=draft.estimated_minutes,
        category=draft.category,
        deadline=draft.deadline,
        earliest_start=draft.earliest_start,
        preferred_time=draft.preferred_time,
    )
    db.add(task)
    db.flush()
    return task
