from datetime import datetime

from sqlalchemy import JSON, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.clock import utcnow
from app.core.scheduling.progress import TaskProgress
from app.db.base import Base


class Task(Base):
    """Work the user wants to get done.

    When it happens is stored separately: each `ScheduledEvent` linked to the
    task is one session of work on it.
    """

    __tablename__ = "tasks"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)

    title: Mapped[str] = mapped_column(String(200))
    difficulty: Mapped[int] = mapped_column(default=3)  # 1 (easy) - 5 (hard)
    # How much the task matters, 1 (low) - 5 (high). Time pressure is not
    # stored here; it follows from the deadline.
    urgency: Mapped[int] = mapped_column(default=3)
    estimated_minutes: Mapped[int] = mapped_column(default=30)
    category: Mapped[str | None] = mapped_column(String(60), nullable=True)

    deadline: Mapped[datetime | None] = mapped_column(nullable=True)
    earliest_start: Mapped[datetime | None] = mapped_column(nullable=True)

    # "morning", "afternoon" or "evening". Only a preference.
    preferred_time: Mapped[str | None] = mapped_column(String(20), nullable=True)

    splittable: Mapped[bool] = mapped_column(default=False)
    min_session_minutes: Mapped[int] = mapped_column(default=30)
    max_session_minutes: Mapped[int] = mapped_column(default=120)

    location: Mapped[dict | None] = mapped_column(JSON(none_as_null=True), nullable=True)
    # Each way, from home. Empty until the user or a route request fills it.
    travel_minutes: Mapped[int | None] = mapped_column(nullable=True)
    travel_source: Mapped[str | None] = mapped_column(String(20), nullable=True)

    # pending -> scheduled -> done ; scheduling can also bounce back to pending
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)

    created_at: Mapped[datetime] = mapped_column(default=utcnow)

    scheduled_events: Mapped[list["ScheduledEvent"]] = relationship(
        back_populates="task", cascade="all, delete-orphan"
    )

    @property
    def completed_minutes(self) -> int:
        return sum(event.completed_minutes for event in self.scheduled_events)

    @property
    def remaining_minutes(self) -> int:
        """Calculated rather than stored, so progress has one source of truth."""
        return TaskProgress.remaining_minutes(
            self.estimated_minutes, self.completed_minutes, self.status == "done"
        )
