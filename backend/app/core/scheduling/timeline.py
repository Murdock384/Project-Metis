"""Turns a planning request into the stretches of time that can hold work."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta

from app.core.scheduling.types import (
    MOST_BUSY_MINUTES,
    MOST_TASK_MINUTES,
    SAME_TASK_GAP_MINUTES,
    PlanRequest,
    PlanTask,
)

Interval = tuple[datetime, datetime]


@dataclass(frozen=True)
class WorkDay:
    """One day's working hours, in UTC so that arithmetic is safe when the
    clocks change."""

    day: date
    start: datetime
    end: datetime
    slot: timedelta

    def next_slot(self, moment: datetime) -> datetime:
        """The first slot boundary at or after `moment`."""
        if moment <= self.start:
            return self.start
        slots = -((self.start - moment) // self.slot)
        return self.start + slots * self.slot


class Timeline:
    """Works out which stretches of time can hold work."""

    @staticmethod
    def work_days(request: PlanRequest) -> list[WorkDay]:
        prefs = request.preferences
        today = request.now.astimezone(prefs.tz).date()
        midnight = time(tzinfo=prefs.tz)

        days = []
        for offset in range(prefs.horizon_days):
            day = today + timedelta(days=offset)
            # Adding hours before converting to UTC gives wall-clock hours.
            local_midnight = datetime.combine(day, midnight)
            start = (local_midnight + timedelta(hours=prefs.work_start_hour)).astimezone(UTC)
            end = (local_midnight + timedelta(hours=prefs.work_end_hour)).astimezone(UTC)
            days.append(WorkDay(day, start, end, timedelta(minutes=prefs.slot_minutes)))
        return days

    @staticmethod
    def free_intervals(start: datetime, end: datetime, busy: Iterable[Interval]) -> list[Interval]:
        """What remains of start-end after removing the busy time."""
        free = []
        cursor = start
        for busy_start, busy_end in sorted(busy):
            if busy_end <= cursor:
                continue
            if busy_start >= end:
                break
            if busy_start > cursor:
                free.append((cursor, busy_start))
            cursor = busy_end
        if cursor < end:
            free.append((cursor, end))
        return free

    @staticmethod
    def busy_for(request: PlanRequest, task: PlanTask) -> list[Interval]:
        """Fixed time as seen by this task, widened by the breaks and trips
        that must fit in between."""
        busy = []
        for block in request.fixed:
            gap = request.preferences.min_break
            if block.task_id == task.id:
                gap = max(gap, timedelta(minutes=SAME_TASK_GAP_MINUTES))
            gap += task.travel + timedelta(minutes=block.travel_minutes)
            busy.append((block.start - gap, block.end + gap))
        return busy

    @staticmethod
    def earliest_start(request: PlanRequest, task: PlanTask) -> datetime:
        soonest = request.now + task.travel
        return max(soonest, task.earliest_start) if task.earliest_start else soonest

    @staticmethod
    def fixed_minutes(day: WorkDay, request: PlanRequest) -> int:
        """Minutes of working hours taken by fixed blocks, counting overlaps once."""
        return Timeline._minutes_taken(day, [(b.start, b.end) for b in request.fixed])

    @staticmethod
    def placed_minutes(day: WorkDay, request: PlanRequest) -> int:
        """Like `fixed_minutes`, but only task work, which the daily limit covers."""
        placed = [(b.start, b.end) for b in request.fixed if b.counts_toward_limit]
        return Timeline._minutes_taken(day, placed)

    @staticmethod
    def normal_allowance(day: WorkDay, request: PlanRequest) -> int:
        """Minutes of new work that fit the user's own daily limit."""
        limit = request.preferences.max_daily_minutes
        return max(0, limit - Timeline.placed_minutes(day, request))

    @staticmethod
    def allowance(day: WorkDay, request: PlanRequest) -> int:
        """Minutes of new work allowed, including any agreed longer days."""
        longer = request.longer_days
        if longer is None or day.day > longer.until:
            return Timeline.normal_allowance(day, request)
        limit = request.preferences.max_daily_minutes
        placed = Timeline.placed_minutes(day, request)
        commitments = Timeline.fixed_minutes(day, request) - placed
        ceiling = min(MOST_TASK_MINUTES, MOST_BUSY_MINUTES - commitments)
        # A ceiling below the user's own limit doesn't take anything away.
        limit = max(limit, min(limit + longer.extra_minutes, ceiling))
        return max(0, limit - placed)

    @staticmethod
    def _minutes_taken(day: WorkDay, busy: list[Interval]) -> int:
        free = Timeline.free_intervals(day.start, day.end, busy)
        free_time = sum((end - start for start, end in free), timedelta())
        return int((day.end - day.start - free_time).total_seconds() // 60)
