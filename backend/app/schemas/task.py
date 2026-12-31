from datetime import datetime
from typing import Literal

from pydantic import AwareDatetime, BaseModel, Field, model_validator

from app.core.scheduling.types import PreferredTime
from app.schemas.location import LocationInput

TaskStatus = Literal["pending", "scheduled", "done"]

NULLABLE_FIELDS = {
    "category",
    "deadline",
    "earliest_start",
    "preferred_time",
    "location",
    "travel_minutes",
}


class TaskBase(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    difficulty: int = Field(default=3, ge=1, le=5)
    urgency: int = Field(default=3, ge=1, le=5, description="How important the task is")
    estimated_minutes: int = Field(default=30, gt=0, le=24 * 60)
    category: str | None = Field(default=None, max_length=60)

    preferred_time: PreferredTime | None = None
    splittable: bool = False
    min_session_minutes: int = Field(default=30, ge=5, le=24 * 60)
    max_session_minutes: int = Field(default=120, ge=5, le=24 * 60)
    location: LocationInput | None = None
    # Each way, from home. Leave empty to have it estimated from the location.
    travel_minutes: int | None = Field(default=None, ge=0, le=240)


class TaskCreate(TaskBase):
    deadline: AwareDatetime | None = None
    earliest_start: AwareDatetime | None = None

    @model_validator(mode="after")
    def check_coherence(self):
        error = coherence_error(self.model_dump())
        if error:
            raise ValueError(error)
        return self


class TaskUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    difficulty: int | None = Field(default=None, ge=1, le=5)
    urgency: int | None = Field(default=None, ge=1, le=5)
    estimated_minutes: int | None = Field(default=None, gt=0, le=24 * 60)
    category: str | None = Field(default=None, max_length=60)
    deadline: AwareDatetime | None = None
    earliest_start: AwareDatetime | None = None
    preferred_time: PreferredTime | None = None
    splittable: bool | None = None
    min_session_minutes: int | None = Field(default=None, ge=5, le=24 * 60)
    max_session_minutes: int | None = Field(default=None, ge=5, le=24 * 60)
    location: LocationInput | None = None
    travel_minutes: int | None = Field(default=None, ge=0, le=240)
    status: TaskStatus | None = None

    @model_validator(mode="after")
    def reject_null_for_required_fields(self):
        for name in self.model_fields_set - NULLABLE_FIELDS:
            if getattr(self, name) is None:
                raise ValueError(f"{name} cannot be null")
        return self


class TaskRead(TaskBase):
    id: int
    user_id: int
    status: str
    deadline: datetime | None
    earliest_start: datetime | None
    travel_source: str | None
    completed_minutes: int
    remaining_minutes: int
    created_at: datetime

    model_config = {"from_attributes": True}


def coherence_error(values: dict) -> str | None:
    """Checks across fields. An update must be merged with the stored task
    first, because it may change only one side of a pair."""
    if values["min_session_minutes"] > values["max_session_minutes"]:
        return "min_session_minutes cannot be longer than max_session_minutes"
    deadline, earliest_start = values["deadline"], values["earliest_start"]
    if deadline and earliest_start and deadline <= earliest_start:
        return "deadline must be after earliest_start"
    return None
