"""What goes into the scheduler and what comes out.

Inputs are Pydantic models, so impossible values are refused before any
planning starts. They forbid extra fields because a misspelt name would
otherwise be silently ignored.

Results are plain dataclasses: a faulty plan must be able to exist for
`PlanValidator` to report it.
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from enum import StrEnum
from typing import Self
from zoneinfo import ZoneInfo

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    NonNegativeInt,
    PositiveInt,
    model_validator,
)

# Two sessions of the same task need a gap, otherwise splitting it into
# shorter sessions would achieve nothing.
SAME_TASK_GAP_MINUTES = 15
# Longer days are only suggested up to these limits.
MOST_TASK_MINUTES = 8 * 60
MOST_BUSY_MINUTES = 10 * 60



class PreferredTime(StrEnum):
    """The part of the day the user asked for."""

    MORNING = "morning"
    AFTERNOON = "afternoon"
    EVENING = "evening"


class PlanPreferences(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    timezone: str = "Europe/Warsaw"
    work_start_hour: int = Field(default=8, ge=0, le=23)
    work_end_hour: int = Field(default=22, ge=1, le=24)
    horizon_days: PositiveInt = 7
    slot_minutes: PositiveInt = 15
    peak_focus_start_hour: int = 9
    peak_focus_end_hour: int = 12
    min_break_minutes: NonNegativeInt = 0
    # Task work only: lectures, meetings and a job don't count.
    max_daily_minutes: NonNegativeInt = 5 * 60
    preferred_categories: frozenset[str] = frozenset()
    disliked_categories: frozenset[str] = frozenset()

    @model_validator(mode="after")
    def check_work_hours(self) -> Self:
        if self.work_end_hour <= self.work_start_hour:
            raise ValueError("work_end_hour must be after work_start_hour")
        return self

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)

    @property
    def min_break(self) -> timedelta:
        return timedelta(minutes=self.min_break_minutes)


class PlanTask(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    id: int
    title: str
    # Work that still needs a place: excludes completed work and anything
    # already covered by a pinned session.
    remaining_minutes: NonNegativeInt
    importance: int = 3
    difficulty: int = 3
    deadline: AwareDatetime | None = None
    earliest_start: AwareDatetime | None = None
    preferred_time: PreferredTime | None = None
    splittable: bool = False
    min_session_minutes: PositiveInt = 30
    max_session_minutes: PositiveInt = 120
    category: str | None = None
    # Each way. Reserved around every session.
    travel_minutes: NonNegativeInt = 0

    @property
    def travel(self) -> timedelta:
        return timedelta(minutes=self.travel_minutes)

    @model_validator(mode="after")
    def check_session_lengths(self) -> Self:
        if self.min_session_minutes > self.max_session_minutes:
            raise ValueError("min_session_minutes cannot be longer than max_session_minutes")
        return self


class FixedBlock(BaseModel):
    """Time the engine must work around: a commitment, trip or pinned session."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    title: str
    start: AwareDatetime
    end: AwareDatetime
    # True for task sessions already on the calendar.
    counts_toward_limit: bool = False
    is_exam: bool = False
    # Set for task sessions, so that more work on the task keeps its distance.
    task_id: int | None = None
    # Reserved before and after, for a session with trips.
    travel_minutes: NonNegativeInt = 0

    @model_validator(mode="after")
    def check_order(self) -> Self:
        if self.end <= self.start:
            raise ValueError("end must be after start")
        return self


class CurrentSession(BaseModel):
    """A session already on the calendar that may move if it has to."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    event_id: int
    task_id: int
    start: AwareDatetime
    end: AwareDatetime
    # What its trips take now, which can differ from the task's estimate.
    travel_minutes: NonNegativeInt = 0

    @property
    def minutes(self) -> int:
        return int((self.end - self.start).total_seconds() // 60)


class LongerDays(BaseModel):
    """Permission to go over the daily limit, up to and including `until`."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    extra_minutes: PositiveInt
    until: date


class PlanRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    now: AwareDatetime
    tasks: tuple[PlanTask, ...]
    fixed: tuple[FixedBlock, ...] = ()
    preferences: PlanPreferences = Field(default_factory=PlanPreferences)
    longer_days: LongerDays | None = None


@dataclass(frozen=True)
class PlannedSession:
    task_id: int
    start: datetime
    end: datetime

    @property
    def minutes(self) -> int:
        return int((self.end - self.start).total_seconds() // 60)


class UnscheduledReason(StrEnum):
    DEADLINE_PASSED = "deadline_passed"
    # Longer than any single day allows, and the user hasn't allowed splitting.
    NEEDS_SPLITTING = "needs_splitting"
    NO_ROOM_BEFORE_DEADLINE = "no_room_before_deadline"
    NO_ROOM_IN_HORIZON = "no_room_in_horizon"


@dataclass(frozen=True)
class UnscheduledWork:
    task_id: int
    minutes: int
    reason: UnscheduledReason


@dataclass(frozen=True)
class Plan:
    sessions: tuple[PlannedSession, ...]
    unscheduled: tuple[UnscheduledWork, ...] = ()


class PlanStrategy(StrEnum):
    """What gives way when the deadline work doesn't all fit."""

    PROTECT_IMPORTANT = "protect_important"
    FIT_MOST = "fit_most"


class OptionKind(StrEnum):
    LONGER_DAYS = "longer_days"
    PROTECT_IMPORTANT = "protect_important"
    FIT_MOST = "fit_most"
    # Within the user's limit, when the two strategies come to the same thing.
    NORMAL_HOURS = "normal_hours"
    # For one session, with everything else staying in place.
    LATER_TODAY = "later_today"
    SMALL_START = "small_start"
    POSTPONE = "postpone"


@dataclass(frozen=True)
class PlanOption:
    kind: OptionKind
    plan: Plan
    longer_days: LongerDays | None = None
