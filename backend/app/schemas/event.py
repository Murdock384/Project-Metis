from datetime import datetime

from pydantic import AwareDatetime, BaseModel, Field, model_validator

from app.schemas.location import LocationInput


class EventCreate(BaseModel):
    """Add something to the calendar by hand.

    With `task_id` this is a session of work on that task. With `title` it is
    a commitment, such as a lecture or an appointment, and no task is created.
    """

    task_id: int | None = None
    title: str | None = Field(default=None, max_length=200)
    category: str | None = Field(default=None, max_length=60)
    location: LocationInput | None = None

    start_time: AwareDatetime
    end_time: AwareDatetime

    @model_validator(mode="after")
    def check_task_reference(self):
        if self.task_id is None and not self.title:
            raise ValueError("Either task_id or title must be provided")
        if self.end_time <= self.start_time:
            raise ValueError("end_time must be after start_time")
        return self


class EventUpdate(BaseModel):
    start_time: AwareDatetime | None = None
    end_time: AwareDatetime | None = None
    pinned: bool | None = None

    @model_validator(mode="after")
    def check_range(self):
        if self.start_time and self.end_time and self.end_time <= self.start_time:
            raise ValueError("end_time must be after start_time")
        return self


class TripLink(BaseModel):
    """What a trip on the calendar belongs to. The route itself is at
    `/transport-events/{id}`."""

    # Empty for trips the user made.
    session_id: int | None
    direction: str | None
    # planned, stale, estimated or too_tight
    status: str


class EventRead(BaseModel):
    id: int
    task_id: int | None
    task_title: str | None
    title: str
    event_type: str
    category: str | None
    location: LocationInput | None = None
    start_time: datetime
    end_time: datetime
    source: str
    pinned: bool
    status: str
    completed_minutes: int
    outcome_source: str | None
    calendar_event_id: str | None
    # Only for trips.
    trip: TripLink | None = None


class ScheduleRunResult(BaseModel):
    scheduled_count: int
    skipped_count: int
    events: list[EventRead]
