"""The format of the scheduler scenario files in evaluation/scenarios/.

Times are local to the user, without a timezone. Tasks are referred to by title.
Extra fields are forbidden because a misspelt key would silently weaken a scenario.
"""

from datetime import date, datetime
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, NaiveDatetime

from app.core.scheduling.types import OptionKind, PlanPreferences, PreferredTime


class ScenarioPreferences(BaseModel):
    model_config = ConfigDict(extra="forbid")

    timezone: str | None = None
    work_start_hour: int | None = None
    work_end_hour: int | None = None
    horizon_days: int | None = None
    slot_minutes: int | None = None
    peak_focus_start_hour: int | None = None
    peak_focus_end_hour: int | None = None
    min_break_minutes: int | None = None
    max_daily_minutes: int | None = None
    preferred_categories: frozenset[str] | None = None
    disliked_categories: frozenset[str] | None = None


class ScenarioTask(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str
    minutes: int
    importance: int = 3
    difficulty: int = 3
    deadline: NaiveDatetime | None = None
    earliest_start: NaiveDatetime | None = None
    preferred_time: PreferredTime | None = None
    splittable: bool = False
    min_session_minutes: int = 30
    max_session_minutes: int = 120
    category: str | None = None
    travel_minutes: int = 0


class ScenarioBlock(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str
    start: NaiveDatetime
    end: NaiveDatetime
    # For task sessions already on the calendar.
    counts_toward_limit: bool = False
    is_exam: bool = False


class ScenarioSession(BaseModel):
    """A session already planned for one of the tasks. It counts as missed if it
    ended before `now`."""

    model_config = ConfigDict(extra="forbid")

    task: str
    start: NaiveDatetime
    end: NaiveDatetime


class ScenarioLongerDays(BaseModel):
    model_config = ConfigDict(extra="forbid")

    extra_minutes: int
    until: date | None = None


class ScenarioExpectations(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fully_scheduled: list[str] = []
    not_scheduled: dict[str, str] = {}
    short_by: dict[str, int] = {}
    session_count: dict[str, int] = {}
    starts_at: dict[str, datetime] = {}
    starts_between: dict[str, tuple[int, int]] = {}
    shortest_session: dict[str, int] = {}
    # Most minutes of work allowed on any one day.
    max_minutes_per_day: int | None = None
    max_minutes_on: dict[date, int] = {}
    ends_by: dict[str, datetime] = {}
    # No work on the task between these moments.
    never_between: dict[str, tuple[datetime, datetime]] = {}
    # Exactly these tasks have a planned session that changes.
    moved: list[str] | None = None
    longer_days: ScenarioLongerDays | None = None


class ScenarioFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    description: str
    # The simplest scheduler expected to satisfy it.
    needs: Literal["baseline", "metis"]
    now: NaiveDatetime
    preferences: ScenarioPreferences = ScenarioPreferences()
    tasks: list[ScenarioTask]
    calendar: list[ScenarioBlock] = []
    # Flexible sessions that Metis planned earlier.
    current: list[ScenarioSession] = []
    # For the plan that keeps to the user's limit and protects important work.
    expect: ScenarioExpectations
    # If given, exactly these options must be offered, in this order.
    options: dict[OptionKind, ScenarioExpectations] = {}

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.preferences.timezone or PlanPreferences().timezone)
