"""Scores how comfortable a finished plan is, whoever made it.

`DayQuality` gives the solver the same score as a cost to minimise. Both use
the weights and limits in this file.
"""

from collections import defaultdict
from dataclasses import dataclass, fields
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, NonNegativeInt

from app.core.scheduling.deadlines import Deadlines
from app.core.scheduling.timeline import Timeline, WorkDay
from app.core.scheduling.types import Plan, PlannedSession, PlanPreferences, PlanRequest, PlanTask

COMFORTABLE_MINUTES = 4 * 60
LATE_EVENING_HOUR = 20
AVERAGE_DIFFICULTY = 3


class ComfortWeights(BaseModel):
    """Points lost. Our own choice, to be tuned."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    # Per minute and per difficulty step above average.
    focus: NonNegativeInt = 6
    evening: NonNegativeInt = 4
    # Per minute, times importance.
    slack: NonNegativeInt = 4
    # Per extra session, and again if it is shorter than the task's minimum.
    scrap: NonNegativeInt = 300
    crowding: NonNegativeInt = 5
    # Per minute and day waited, twice that with a deadline.
    timing: NonNegativeInt = 1


WEIGHTS = ComfortWeights()


@dataclass(frozen=True)
class ComfortPoints:
    """Points per part of the score."""

    focus: int = 0
    slack: int = 0
    evening: int = 0
    scraps: int = 0
    crowding: int = 0
    timing: int = 0

    @property
    def total(self) -> int:
        return sum(getattr(self, field.name) for field in fields(self))


@dataclass(frozen=True)
class PlanScore:
    lost: ComfortPoints
    most: int
    # The same parts in units a person can check.
    unfocused_minutes: int
    due_day_minutes: int
    evening_minutes: int
    extra_sessions: int
    short_sessions: int
    crowded_minutes: int

    @property
    def percent(self) -> float:
        return 100 * (1 - self.lost.total / self.most) if self.most else 100.0


class ComfortRules:
    """What the parts of the score mean, shared with the solver."""

    @staticmethod
    def hardness(task: PlanTask) -> int:
        return max(0, task.difficulty - AVERAGE_DIFFICULTY)

    @staticmethod
    def focus_window(prefs: PlanPreferences) -> tuple[int, int]:
        """Minutes from the start of the working day."""
        start, end = (
            max(0, min(hour, prefs.work_end_hour) - prefs.work_start_hour) * 60
            for hour in (prefs.peak_focus_start_hour, prefs.peak_focus_end_hour)
        )
        return start, max(start, end)

    @staticmethod
    def evening_start(prefs: PlanPreferences) -> int:
        """Minutes from the start of the working day. Late focus hours move it."""
        hour = max(LATE_EVENING_HOUR, prefs.peak_focus_end_hour, prefs.work_start_hour)
        return (hour - prefs.work_start_hour) * 60

    @staticmethod
    def short_limit(task: PlanTask) -> int:
        """Shorter sessions than this are scraps. Unsplit work never is."""
        if not task.splittable or task.remaining_minutes < task.min_session_minutes:
            return 0
        return task.min_session_minutes

    @staticmethod
    def timing_per_minute(task: PlanTask, day_index: int, weights: ComfortWeights) -> int:
        return day_index * (2 if task.deadline else 1) * weights.timing


class PlanScorer:
    """Works out the points a plan loses."""

    @staticmethod
    def score(request: PlanRequest, plan: Plan, weights: ComfortWeights = WEIGHTS) -> PlanScore:
        prefs = request.preferences
        tasks = {task.id: task for task in request.tasks}
        days = {day.day: (index, day) for index, day in enumerate(Timeline.work_days(request))}
        focus_window = ComfortRules.focus_window(prefs)
        evening = (ComfortRules.evening_start(prefs), 24 * 60)

        focus = late = timing = unfocused = evening_minutes = short = 0
        per_day: dict[date, int] = defaultdict(int)
        per_task: dict[int, int] = defaultdict(int)
        for session in plan.sessions:
            task = tasks[session.task_id]
            index, day = days[session.start.astimezone(prefs.tz).date()]
            per_day[day.day] += session.minutes
            per_task[task.id] += 1
            short += session.minutes < ComfortRules.short_limit(task)

            hardness = ComfortRules.hardness(task)
            if hardness:
                outside = session.minutes - PlanScorer._overlap(session, day, focus_window)
                in_evening = PlanScorer._overlap(session, day, evening)
                unfocused += outside
                evening_minutes += in_evening
                focus += hardness * outside
                late += hardness * in_evening
            slot = PlanScorer._offset(day, session.start) // prefs.slot_minutes
            timing += session.minutes * ComfortRules.timing_per_minute(task, index, weights)
            timing += task.importance * slot * weights.timing

        due_day = Deadlines.due_day_minutes(request, plan)
        crowded = sum(
            PlanScorer._crowded(request, days[day][1], worked) for day, worked in per_day.items()
        )
        extra = sum(count - 1 for count in per_task.values())
        lost = ComfortPoints(
            focus=weights.focus * focus,
            slack=weights.slack * sum(tasks[i].importance * m for i, m in due_day.items()),
            evening=weights.evening * late,
            scraps=weights.scrap * (extra + short),
            crowding=weights.crowding * crowded,
            timing=timing,
        )
        return PlanScore(
            lost=lost,
            most=PlanScorer._most(request, weights),
            unfocused_minutes=unfocused,
            due_day_minutes=sum(due_day.values()),
            evening_minutes=evening_minutes,
            extra_sessions=extra,
            short_sessions=short,
            crowded_minutes=crowded,
        )

    @staticmethod
    def _most(request: PlanRequest, weights: ComfortWeights) -> int:
        """A loose ceiling on the points any plan could lose. It depends only on
        the request, so two plans for the same week are comparable."""
        prefs = request.preferences
        due = {task.id for task in Deadlines.due_tasks(request)}
        days = Timeline.work_days(request)
        slots = (prefs.work_end_hour - prefs.work_start_hour) * 60 // prefs.slot_minutes
        most = 0
        for task in request.tasks:
            minutes = task.remaining_minutes
            if not minutes:
                continue
            last_day = len(days) - 1
            if task.id in due:
                last_day = sum(day.start < task.deadline for day in days[1:])
            hardness = ComfortRules.hardness(task)
            sessions, short = 1, 0
            if ComfortRules.short_limit(task):
                # Only one session may be under the minimum.
                sessions, short = -(-minutes // task.min_session_minutes), 1
            per_minute = hardness * (weights.focus + weights.evening) + weights.crowding
            per_minute += ComfortRules.timing_per_minute(task, last_day, weights)
            if task.id in due:
                per_minute += weights.slack * task.importance
            most += minutes * per_minute
            most += weights.scrap * (sessions - 1 + short)
            most += weights.timing * task.importance * slots * sessions
        return most

    @staticmethod
    def _crowded(request: PlanRequest, day: WorkDay, worked: int) -> int:
        """Only what the work adds: a full day of lectures isn't the plan's fault."""
        fixed = Timeline.fixed_minutes(day, request)
        return max(0, fixed + worked - max(COMFORTABLE_MINUTES, fixed))

    @staticmethod
    def _offset(day: WorkDay, moment: datetime) -> int:
        return int((moment - day.start).total_seconds() // 60)

    @staticmethod
    def _overlap(session: PlannedSession, day: WorkDay, window: tuple[int, int]) -> int:
        start = max(PlanScorer._offset(day, session.start), window[0])
        end = min(PlanScorer._offset(day, session.end), window[1])
        return max(0, end - start)
