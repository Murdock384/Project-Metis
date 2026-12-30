"""Places task drafts on the calendar and saves them once confirmed."""

from datetime import datetime, timedelta
from typing import NamedTuple

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.scheduled_event import ScheduledEvent
from app.models.task import Task
from app.models.user_preference import UserPreference
from app.schemas.assistant import ConfirmDraft, Draft, PlannedDraft
from app.services.planning_service import to_scheduler_preferences
from app.services.scheduler_service import BusyBlock, SchedulableTask, schedule_pending_tasks


class ConfirmConflict(Exception):
    """The plan the user saw no longer fits the calendar."""


class _Span(NamedTuple):
    start: datetime
    end: datetime
    title: str


def _load_spans(db: Session, user_id: int) -> list[_Span]:
    events = db.scalars(select(ScheduledEvent).where(ScheduledEvent.user_id == user_id)).all()
    return [_Span(e.start_time, e.end_time, e.task.title) for e in events]


def _overlapping(start: datetime, end: datetime, spans: list[_Span]) -> _Span | None:
    return next((span for span in spans if start < span.end and span.start < end), None)


def _end(draft: Draft, start: datetime) -> datetime:
    return start + timedelta(minutes=draft.estimated_minutes)


def plan_drafts(
    db: Session, user_id: int, preference: UserPreference, drafts: list[Draft], now: datetime
) -> list[PlannedDraft]:
    """Propose a time for every draft without saving anything.

    Drafts with an exact time keep it and are only checked. The solver places
    the rest around them and the existing calendar.
    """
    events = _load_spans(db, user_id)
    planned: dict[str, PlannedDraft] = {}

    fixed: list[_Span] = []
    for draft in drafts:
        if draft.fixed_start is None:
            continue
        start, end = draft.fixed_start, _end(draft, draft.fixed_start)
        clash = _overlapping(start, end, events + fixed)
        note = None
        if start < now:
            note = "This time has already passed."
        elif clash is not None:
            note = f"Overlaps with {clash.title} ({clash.start:%H:%M}-{clash.end:%H:%M})."
        elif draft.deadline is not None and end > draft.deadline:
            note = "Finishes after its deadline."
        fixed.append(_Span(start, end, draft.title))
        planned[draft.id] = PlannedDraft(
            **draft.model_dump(),
            start_time=start,
            end_time=end,
            status="conflict" if note else "placed",
            note=note,
        )

    flexible = [draft for draft in drafts if draft.fixed_start is None]
    results = schedule_pending_tasks(
        [
            SchedulableTask(
                id=index,
                urgency=draft.urgency,
                difficulty=draft.difficulty,
                estimated_minutes=draft.estimated_minutes,
                category=draft.category,
                deadline=draft.deadline,
                earliest_start=draft.earliest_start,
                preferred_time=draft.preferred_time,
            )
            for index, draft in enumerate(flexible)
        ],
        [BusyBlock(start_time=span.start, end_time=span.end) for span in events + fixed],
        to_scheduler_preferences(preference),
        now=now,
    )
    for result in results:
        draft = flexible[result.task_id]
        planned[draft.id] = PlannedDraft(
            **draft.model_dump(),
            start_time=result.start_time if result.scheduled else None,
            end_time=result.end_time if result.scheduled else None,
            status="placed" if result.scheduled else "unplaced",
            note=None if result.scheduled else _unplaced_note(draft, preference, now),
        )

    return [planned[draft.id] for draft in drafts]


def _unplaced_note(draft: Draft, preference: UserPreference, now: datetime) -> str:
    working_minutes = (preference.work_end_hour - preference.work_start_hour) * 60
    if draft.estimated_minutes > working_minutes:
        return "Longer than your working day. Try splitting it up."
    if draft.deadline is not None and _end(draft, now) > draft.deadline:
        return "There isn't enough time left before its deadline."
    horizon_end = (now + timedelta(days=preference.horizon_days)).date()
    if draft.earliest_start is not None and draft.earliest_start.date() >= horizon_end:
        return f"Starts beyond the {preference.horizon_days} days Metis plans ahead."
    if draft.deadline is not None:
        return "No free time before its deadline."
    return f"No free time in the next {preference.horizon_days} days."


def confirm_drafts(
    db: Session, user_id: int, drafts: list[ConfirmDraft], now: datetime
) -> tuple[list[ScheduledEvent], list[Task]]:
    """Save drafts at the times the user agreed to, all or nothing.

    Times are checked again because the calendar or the clock may have moved
    on since they were proposed.
    """
    taken = _load_spans(db, user_id)
    placements: list[tuple[ConfirmDraft, datetime | None]] = []
    for draft in drafts:
        start = draft.fixed_start or draft.start_time
        if start is not None:
            end = _end(draft, start)
            clash = _overlapping(start, end, taken)
            if start < now:
                raise ConfirmConflict(f"The time for {draft.title} has already passed.")
            if clash is not None:
                raise ConfirmConflict(f"{draft.title} now overlaps with {clash.title}.")
            if draft.deadline is not None and end > draft.deadline:
                raise ConfirmConflict(f"{draft.title} would finish after its deadline.")
            if draft.fixed_start is None and draft.earliest_start and start < draft.earliest_start:
                raise ConfirmConflict(f"{draft.title} would start too early.")
            taken.append(_Span(start, end, draft.title))
        placements.append((draft, start))

    events: list[ScheduledEvent] = []
    pending: list[Task] = []
    for draft, start in placements:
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
            status="pending" if start is None else "scheduled",
        )
        db.add(task)
        if start is None:
            pending.append(task)
            continue
        event = ScheduledEvent(
            task=task,
            user_id=user_id,
            start_time=start,
            end_time=_end(draft, start),
            source="manual" if draft.fixed_start else "scheduler",
        )
        db.add(event)
        events.append(event)
    db.commit()
    return events, pending
