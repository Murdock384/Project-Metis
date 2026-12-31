from datetime import datetime

from sqlalchemy import JSON, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.clock import utcnow
from app.db.base import Base


class Proposal(Base):
    """A suggested change to the calendar, waiting for the user's decision.

    Proposals never touch `scheduled_events` until approved, so the app can
    show the current calendar and the proposed one side by side.
    """

    __tablename__ = "proposals"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)

    # What caused it, "first_plan", "plan_changed", "missed_session" or
    # "session" (choices for one session).
    trigger: Mapped[str] = mapped_column(String(30))
    # pending, approved, rejected or expired
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)

    # Options with their list of changes; format in docs/scheduling-spec.md.
    options_json: Mapped[list] = mapped_column(JSON, default=list)
    approved_option_id: Mapped[str | None] = mapped_column(String(40), nullable=True)

    # Identifies the calendar this was calculated from, so an outdated
    # proposal can be refused.
    base_version: Mapped[str] = mapped_column(String(64))

    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    expires_at: Mapped[datetime | None] = mapped_column(nullable=True)
