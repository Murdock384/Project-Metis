"""What the user tells us about a planned session."""

from typing import Literal, Self

from pydantic import BaseModel, Field, model_validator

from app.schemas.event import EventRead


class CheckIn(BaseModel):
    outcome: Literal["done", "partial", "missed"]
    # Only for "partial".
    completed_minutes: int | None = Field(default=None, gt=0, le=24 * 60)

    @model_validator(mode="after")
    def check_minutes(self) -> Self:
        if (self.outcome == "partial") != (self.completed_minutes is not None):
            raise ValueError("completed_minutes is needed for 'partial', and only then")
        return self


class CheckInResult(BaseModel):
    event: EventRead
    task_status: str
    # Work of this task without a place on the calendar. Above zero is the
    # moment to offer a new plan.
    waiting_minutes: int
