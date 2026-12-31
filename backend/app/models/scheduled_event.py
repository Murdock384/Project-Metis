from datetime import datetime

from sqlalchemy import JSON, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.clock import utcnow
from app.db.base import Base


class ScheduledEvent(Base):
    """Canonical calendar entry. This table (NOT any external calendar
    service) is the source of truth the mobile calendar UI renders from.

    `calendar_event_id` is kept nullable now so a future Google Calendar
    adapter can attach an external event id without a schema change.
    """

    __tablename__ = "scheduled_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    # Set only for sessions of work on a task. Commitments and trips have none.
    task_id: Mapped[int | None] = mapped_column(ForeignKey("tasks.id"), index=True, nullable=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)

    # "task", "commitment", or "transport".  `source` says who placed it;
    # event_type says what it represents.
    event_type: Mapped[str] = mapped_column(String(20), default="task")
    title: Mapped[str] = mapped_column(String(200))
    # Commitments have no task to take a category from.
    category: Mapped[str | None] = mapped_column(String(60), nullable=True)
    location: Mapped[dict | None] = mapped_column(JSON(none_as_null=True), nullable=True)

    start_time: Mapped[datetime] = mapped_column(index=True)
    end_time: Mapped[datetime]

    # "scheduler" (placed by the OR-Tools engine) or "manual" (user drag/edit/quick-add)
    source: Mapped[str] = mapped_column(String(20), default="scheduler")

    # The engine never moves a pinned event.
    pinned: Mapped[bool] = mapped_column(default=False)

    # planned, in_progress, completed, partial or missed. "needs_check_in" is
    # worked out from the clock rather than stored.
    status: Mapped[str] = mapped_column(String(20), default="planned", index=True)
    completed_minutes: Mapped[int] = mapped_column(default=0)
    # "user" if they told us the outcome, "assumed" if Metis inferred it.
    outcome_source: Mapped[str | None] = mapped_column(String(20), nullable=True)

    calendar_event_id: Mapped[str | None] = mapped_column(String(255), nullable=True)

    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow, onupdate=utcnow)

    task: Mapped["Task | None"] = relationship(back_populates="scheduled_events")
    transport_schedule: Mapped["TransportSchedule | None"] = relationship(
        back_populates="scheduled_event",
        cascade="all, delete-orphan",
        uselist=False,
        foreign_keys="TransportSchedule.scheduled_event_id",
    )
