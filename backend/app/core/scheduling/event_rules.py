from dataclasses import dataclass
from datetime import datetime

EXAM_CATEGORY = "exam"


@dataclass(frozen=True)
class ManualEntry:
    """How something the user adds by hand is recorded."""

    event_type: str
    source: str = "manual"
    pinned: bool = True


@dataclass(frozen=True)
class EditOutcome:
    """What else changes when the user edits an event."""

    source: str | None = None
    pinned: bool | None = None
    route_is_stale: bool = False


class EventRules:
    """Decides how the user's own calendar actions are recorded and read."""

    @staticmethod
    def is_exam(category: str | None) -> bool:
        return category is not None and category.strip().lower() == EXAM_CATEGORY

    @staticmethod
    def is_flexible(
        event_type: str, pinned: bool, status: str, start: datetime, now: datetime
    ) -> bool:
        """Whether Metis may suggest moving it."""
        return event_type == "task" and not pinned and status == "planned" and start >= now

    @staticmethod
    def manual_entry(has_task: bool) -> ManualEntry:
        return ManualEntry(event_type="task" if has_task else "commitment")

    @staticmethod
    def edit(was_moved: bool, requested_pin: bool | None, has_route: bool) -> EditOutcome:
        if not was_moved:
            return EditOutcome(pinned=requested_pin)
        # Moving something by hand pins it, unless the user says otherwise. A
        # moved trip no longer matches the provider's itinerary.
        return EditOutcome(
            source="manual",
            pinned=True if requested_pin is None else requested_pin,
            route_is_stale=has_route,
        )
