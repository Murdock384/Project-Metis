"""The comfort score as a cost for the solver. Lower is better.

Only used once deadlines and coverage are locked in, so nothing here can cost
the user a deadline. Meanings and weights are in `plan_score`, which measures
finished plans the same way.
"""

from datetime import timedelta

from ortools.sat.python import cp_model

from app.core.scheduling.candidates import Candidate
from app.core.scheduling.deadlines import Deadlines
from app.core.scheduling.plan_score import COMFORTABLE_MINUTES, WEIGHTS, ComfortRules
from app.core.scheduling.timeline import Timeline
from app.core.scheduling.types import PlanRequest


class DayQuality:
    """Builds the comfort objective."""

    @staticmethod
    def cost(
        model: cp_model.CpModel, request: PlanRequest, candidates: list[Candidate]
    ) -> cp_model.LinearExprT:
        terms = [WEIGHTS.slack * DayQuality.due_day_work(request, candidates)]
        for number, candidate in enumerate(candidates):
            terms.append(DayQuality._lateness(model, candidate, number))
            terms.append(DayQuality._unpreferred(model, request, candidate, number))
            # An exam blocks its own time, so a free stretch is wholly before
            # or after it.
            window = candidate.window
            opening = window.day.start + timedelta(minutes=window.start)
            pressure = ComfortRules.exam_pressure(request, candidate.task, opening)
            terms.append(WEIGHTS.exams * pressure * candidate.length)
            hardness = ComfortRules.hardness(request.preferences, candidate.task)
            if hardness:
                focus = DayQuality._focus_minutes(model, request, candidate, number)
                evening = DayQuality._evening_minutes(model, request, candidate, number)
                terms.append(WEIGHTS.focus * hardness * (candidate.length - focus))
                terms.append(WEIGHTS.evening * hardness * evening)
        terms += DayQuality._scraps(model, candidates)
        terms += DayQuality._crowding(model, request, candidates)
        return sum(terms)

    @staticmethod
    def due_day_work(
        request: PlanRequest, candidates: list[Candidate]
    ) -> cp_model.LinearExprT:
        """Minutes left to the due date, times importance."""
        return sum(
            c.task.importance * c.length
            for c in candidates
            if Deadlines.is_avoidably_late(request, c.task, c.window.day.day)
        )

    @staticmethod
    def short_sessions(candidates: list[Candidate]) -> cp_model.LinearExprT:
        return sum(c.is_short for c in candidates if ComfortRules.short_limit(c.task))

    @staticmethod
    def _lateness(
        model: cp_model.CpModel, candidate: Candidate, number: int
    ) -> cp_model.LinearExprT:
        """Earlier days are better, more so for work with a deadline. Within a
        day, more important work goes first."""
        task = candidate.task
        per_minute = ComfortRules.timing_per_minute(task, candidate.window.day_index, WEIGHTS)
        # Time of day, counted from the start of the working day. An unused
        # session must cost nothing, or a late free gap would look as good as
        # an early one.
        time_of_day = model.NewIntVar(0, 24 * 60, f"time_of_day_{number}")
        model.Add(time_of_day == candidate.slot).OnlyEnforceIf(candidate.used)
        model.Add(time_of_day == 0).OnlyEnforceIf(candidate.used.Not())
        return per_minute * candidate.length + WEIGHTS.timing * task.importance * time_of_day

    @staticmethod
    def _unpreferred(
        model: cp_model.CpModel, request: PlanRequest, candidate: Candidate, number: int
    ) -> cp_model.LinearExprT:
        """The cost of starting outside the part of the day the user asked for."""
        preferred = ComfortRules.preferred_window(request.preferences, candidate.task)
        if preferred is None:
            return 0
        start, end = preferred
        inside = model.NewBoolVar(f"preferred_{number}")
        model.Add(candidate.start >= start).OnlyEnforceIf(inside)
        model.Add(candidate.start < end).OnlyEnforceIf(inside)
        outside = model.NewBoolVar(f"unpreferred_{number}")
        model.Add(outside >= candidate.used - inside)
        return WEIGHTS.preferred_time * outside

    @staticmethod
    def _focus_minutes(
        model: cp_model.CpModel, request: PlanRequest, candidate: Candidate, number: int
    ) -> cp_model.IntVar:
        """At most the minutes in focus hours; minimising the cost makes it exact."""
        focus_start, focus_end = ComfortRules.focus_window(request.preferences)
        in_focus = model.NewBoolVar(f"in_focus_{number}")
        minutes = model.NewIntVar(0, focus_end - focus_start, f"focus_{number}")
        end = candidate.start + candidate.length
        model.Add(minutes <= end - focus_start).OnlyEnforceIf(in_focus)
        model.Add(minutes <= focus_end - candidate.start).OnlyEnforceIf(in_focus)
        model.Add(minutes == 0).OnlyEnforceIf(in_focus.Not())
        model.Add(minutes <= candidate.length)
        return minutes

    @staticmethod
    def _evening_minutes(
        model: cp_model.CpModel, request: PlanRequest, candidate: Candidate, number: int
    ) -> cp_model.LinearExprT:
        """At least the minutes in the late evening; minimising makes it exact."""
        evening = ComfortRules.evening_start(request.preferences)
        if candidate.window.end <= evening:
            return 0
        minutes = model.NewIntVar(0, candidate.window.end, f"evening_{number}")
        # Either the whole session or what comes after the evening starts,
        # whichever is less.
        whole = model.NewBoolVar(f"whole_evening_{number}")
        model.Add(minutes >= candidate.length).OnlyEnforceIf(whole)
        end = candidate.start + candidate.length
        model.Add(minutes >= end - evening).OnlyEnforceIf(whole.Not())
        return minutes

    @staticmethod
    def _scraps(
        model: cp_model.CpModel, candidates: list[Candidate]
    ) -> list[cp_model.LinearExprT]:
        by_task: dict[int, list[Candidate]] = {}
        for candidate in candidates:
            if candidate.task.splittable:
                by_task.setdefault(candidate.task.id, []).append(candidate)
        costs = []
        for task_id, own in by_task.items():
            extra = model.NewIntVar(0, len(own), f"extra_sessions_{task_id}")
            model.Add(extra >= sum(c.used for c in own) - 1)
            costs.append(WEIGHTS.scrap * extra)
            if ComfortRules.short_limit(own[0].task):
                costs.append(WEIGHTS.scrap * sum(c.is_short for c in own))
        return costs

    @staticmethod
    def _crowding(
        model: cp_model.CpModel, request: PlanRequest, candidates: list[Candidate]
    ) -> list[cp_model.LinearExprT]:
        costs = []
        for index, day in enumerate(Timeline.work_days(request)):
            lengths = [c.length for c in candidates if c.window.day_index == index]
            if not lengths:
                continue
            fixed = Timeline.fixed_minutes(day, request)
            excess = model.NewIntVar(0, Timeline.allowance(day, request), f"excess_{index}")
            model.Add(excess >= fixed + sum(lengths) - max(COMFORTABLE_MINUTES, fixed))
            costs.append(WEIGHTS.crowding * excess)
        return costs
