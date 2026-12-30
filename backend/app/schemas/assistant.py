from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.core.time import LocalDatetime
from app.schemas.event import EventRead
from app.schemas.task import PreferredTime, TaskRead

MAX_DRAFTS = 20
MAX_MESSAGE_LENGTH = 4000

DraftStatus = Literal["placed", "conflict", "unplaced"]


class Draft(BaseModel):
    """A task the assistant proposes. It lives in the app, not the database,
    until the user confirms it."""

    id: str = Field(min_length=1, max_length=40)
    title: str = Field(min_length=1, max_length=200)
    estimated_minutes: int = Field(default=30, gt=0, le=24 * 60)
    urgency: int = Field(default=3, ge=1, le=5)
    difficulty: int = Field(default=3, ge=1, le=5)
    category: str | None = Field(default=None, max_length=60)

    # Set only when the user named an exact time ("at 3pm"). Every other
    # draft is placed by the solver.
    fixed_start: LocalDatetime | None = None
    earliest_start: LocalDatetime | None = None
    deadline: LocalDatetime | None = None
    preferred_time: PreferredTime | None = None

    # Names of fields the model filled in without being told, so the app can
    # ask the user to check them.
    guessed: list[str] = Field(default_factory=list, max_length=20)


class PlannedDraft(Draft):
    start_time: datetime | None = None
    end_time: datetime | None = None
    status: DraftStatus
    note: str | None = None


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    text: str = Field(max_length=MAX_MESSAGE_LENGTH)


class PlanRequest(BaseModel):
    message: str = Field(default="", max_length=MAX_MESSAGE_LENGTH)
    history: list[ChatTurn] = Field(default_factory=list, max_length=50)
    drafts: list[Draft] = Field(default_factory=list, max_length=MAX_DRAFTS)


class PlanResponse(BaseModel):
    transcript: str | None
    reply: str
    question: str | None
    drafts: list[PlannedDraft]


class PreviewRequest(BaseModel):
    drafts: list[Draft] = Field(max_length=MAX_DRAFTS)


class PreviewResponse(BaseModel):
    drafts: list[PlannedDraft]


class ConfirmDraft(Draft):
    """`start_time` is the time the user saw and agreed to; None saves the
    draft as a pending task."""

    start_time: LocalDatetime | None = None


class ConfirmRequest(BaseModel):
    drafts: list[ConfirmDraft] = Field(min_length=1, max_length=MAX_DRAFTS)


class ConfirmResponse(BaseModel):
    events: list[EventRead]
    pending_tasks: list[TaskRead]
