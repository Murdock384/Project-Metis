"""Suggested changes to the calendar, as the app shows them."""

from datetime import date
from typing import Literal

from pydantic import AwareDatetime, BaseModel

from app.core.scheduling.deadline_report import DeadlineStatus
from app.core.scheduling.plan_diff import ChangeType
from app.core.scheduling.types import OptionKind, UnscheduledReason


class TimeSpan(BaseModel):
    start: AwareDatetime
    end: AwareDatetime


class ProposedTrip(BaseModel):
    direction: Literal["there", "back"]
    start: AwareDatetime
    end: AwareDatetime
    # "user", "google" (an estimate) or "assumed" (nothing is known yet).
    source: str


class ProposedChange(BaseModel):
    """One difference from the current calendar. What isn't listed stays."""

    type: ChangeType
    # Empty for something new.
    event_id: int | None = None
    task_id: int | None = None
    title: str
    before: TimeSpan | None = None
    after: TimeSpan | None = None
    # The trips around the new place.
    trips: list[ProposedTrip] = []


class ProposedDeadline(BaseModel):
    task_id: int
    title: str
    status: DeadlineStatus
    deadline: AwareDatetime
    missing_minutes: int
    spare_minutes: int | None


class ProposedLeftover(BaseModel):
    task_id: int
    title: str
    minutes: int
    reason: UnscheduledReason


class ProposedLongerDays(BaseModel):
    extra_minutes_per_day: int
    until: date


class ProposalOption(BaseModel):
    id: OptionKind
    # False on every option when the choice is the user's.
    recommended: bool
    changes: list[ProposedChange]
    deadlines: list[ProposedDeadline]
    unscheduled: list[ProposedLeftover]
    longer_days: ProposedLongerDays | None = None
    comfort_percent: int


class ProposalRead(BaseModel):
    id: int
    status: Literal["pending", "approved", "rejected", "expired"]
    trigger: str
    created_at: AwareDatetime
    approved_option_id: OptionKind | None
    options: list[ProposalOption]


class ProposalApprove(BaseModel):
    option_id: OptionKind
