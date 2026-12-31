from datetime import datetime, timedelta

from app.schemas.transport_models import RefreshReason


class TripTiming:
    """Works out the times that matter for one journey."""

    @staticmethod
    def routing_arrival(desired_arrival: datetime, buffer_minutes: int) -> datetime:
        """What to ask the provider for, leaving a margin at the destination."""
        return desired_arrival - timedelta(minutes=buffer_minutes)

    @staticmethod
    def must_leave_now(reason: RefreshReason, now: datetime, safe_leave: datetime) -> bool:
        """Once it is time to leave, arrive-by routing can be impossible, so
        the earliest route departing now is used and lateness is reported."""
        return reason == RefreshReason.RUNNING_LATE or now >= safe_leave

    @staticmethod
    def late_by_minutes(arrival: datetime, requested_arrival: datetime) -> int:
        return max(0, int((arrival - requested_arrival).total_seconds() // 60))
