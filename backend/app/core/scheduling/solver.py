"""The Metis scheduler: the ranking rules in docs/scheduling-spec.md.

Each level is solved and then locked before the next, so a lower rule can
never cost a higher one.
"""

from datetime import timedelta

from ortools.sat.python import cp_model

from app.core.scheduling.baseline import BaselineScheduler
from app.core.scheduling.candidates import Candidate, SessionCandidates
from app.core.scheduling.day_quality import DayQuality
from app.core.scheduling.deadlines import Deadlines
from app.core.scheduling.timeline import Timeline
from app.core.scheduling.types import (
    Plan,
    PlannedSession,
    PlanRequest,
    PlanStrategy,
    PlanTask,
    UnscheduledWork,
)
from app.core.scheduling.unscheduled import UnscheduledExplainer

SECONDS_PER_LEVEL = 1.5
# The comfort score weighs many things at once, so it is the hardest to solve.
COMFORT_TIME_FACTOR = 2
# Problems this small gain nothing from more.
THREADS = 8
# Room to spread work beyond where the simple plan ends.
SPARE_DAYS = 7


class MetisScheduler:
    """Plans outstanding work around fixed commitments."""

    @staticmethod
    def plan(
        request: PlanRequest,
        strategy: PlanStrategy = PlanStrategy.PROTECT_IMPORTANT,
        seconds_per_level: float = SECONDS_PER_LEVEL,
        deadlines_only: bool = False,
        threads: int = THREADS,
    ) -> Plan:
        """`deadlines_only` skips the comfort score, for a quick look at how
        early the work can be finished."""
        baseline = BaselineScheduler.plan(request)
        model = cp_model.CpModel()
        day_count = MetisScheduler._day_count(request, baseline)
        candidates = SessionCandidates.build(model, request, day_count)
        if not candidates:
            return baseline
        MetisScheduler._hint_from(model, request, candidates, baseline)

        due = Deadlines.due_tasks(request)
        other = [task for task in request.tasks if task not in due]
        all_due = MetisScheduler._missing_work(due, candidates)
        levels = [MetisScheduler._missing_work(other, candidates)]
        # Built before solving, so that hints cover all of its variables.
        comfort = 0 if deadlines_only else DayQuality.cost(model, request, candidates)
        # Normally part of the comfort score, but the whole point of longer days.
        if deadlines_only or request.longer_days:
            levels.append(DayQuality.due_day_work(request, candidates))
        if not deadlines_only:
            if request.longer_days:
                levels.append(MetisScheduler._extra_work(model, request, candidates))

        solver = cp_model.CpSolver()
        sessions: list[PlannedSession] | None = None

        def minimise(cost: cp_model.LinearExprT, seconds: float = seconds_per_level) -> int | None:
            """The best value found, or None if the search ran out of time."""
            nonlocal solver, sessions
            # No cost is ever negative, so zero can't be improved.
            if sessions is not None and solver.Value(cost) == 0:
                return 0
            model.Minimize(cost)
            solver = cp_model.CpSolver()
            solver.parameters.max_time_in_seconds = seconds
            solver.parameters.num_workers = threads
            if solver.Solve(model) not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
                return None
            sessions = MetisScheduler._sessions(solver, candidates)
            MetisScheduler._hint_from_solution(model, solver)
            return int(solver.ObjectiveValue())

        # Which work gives way only matters when something has to.
        missing = minimise(all_due)
        if missing and strategy is PlanStrategy.PROTECT_IMPORTANT:
            groups = Deadlines.by_importance(due)
            levels = [MetisScheduler._missing_work(g, candidates) for g in groups] + levels
        elif missing is not None:
            model.Add(all_due <= missing)
        for cost in levels:
            best = minimise(cost)
            if best is None:
                break
            model.Add(cost <= best)
        else:
            if not deadlines_only:
                minimise(comfort, seconds_per_level * COMFORT_TIME_FACTOR)

        if sessions is None:
            return baseline
        plan = MetisScheduler._to_plan(request, sessions)
        # A search cut short must never cost a deadline the simple plan keeps.
        # On a tie, `min` keeps the first.
        return min(
            (plan, baseline), key=lambda p: MetisScheduler._shortfall(due, other, p, strategy)
        )

    @staticmethod
    def _day_count(request: PlanRequest, baseline: Plan) -> int:
        """Long horizons make the search much harder, so skip days that the
        work cannot need. If something didn't fit, every day matters."""
        if baseline.unscheduled or not baseline.sessions:
            return request.preferences.horizon_days
        days = Timeline.work_days(request)
        last = max(session.start for session in baseline.sessions)
        used = sum(day.start <= last for day in days)
        return min(request.preferences.horizon_days, used + SPARE_DAYS)

    @staticmethod
    def _shortfall(
        due: list[PlanTask], other: list[PlanTask], plan: Plan, strategy: PlanStrategy
    ) -> tuple[int, ...]:
        """Importance-weighted minutes left out: deadline work first."""
        protect = strategy is PlanStrategy.PROTECT_IMPORTANT
        groups = Deadlines.by_importance(due) if protect else [due]
        return tuple(Deadlines.weighted_missing(tasks, plan) for tasks in [*groups, other])

    @staticmethod
    def _missing_work(
        tasks: list[PlanTask], candidates: list[Candidate]
    ) -> cp_model.LinearExprT:
        planned: dict[int, list] = {task.id: [] for task in tasks}
        for candidate in candidates:
            if candidate.task.id in planned:
                planned[candidate.task.id].append(candidate.length)
        return sum(
            task.importance * (task.remaining_minutes - sum(planned[task.id])) for task in tasks
        )

    @staticmethod
    def _extra_work(
        model: cp_model.CpModel, request: PlanRequest, candidates: list[Candidate]
    ) -> cp_model.LinearExprT:
        """Minutes beyond the user's own daily limit."""
        extras = []
        for index, day in enumerate(Timeline.work_days(request)):
            lengths = [c.length for c in candidates if c.window.day_index == index]
            normal = Timeline.normal_allowance(day, request)
            most = Timeline.allowance(day, request) - normal
            if lengths and most > 0:
                extra = model.NewIntVar(0, most, f"extra_{index}")
                model.Add(extra >= sum(lengths) - normal)
                extras.append(extra)
        return sum(extras)

    @staticmethod
    def _hint_from(
        model: cp_model.CpModel,
        request: PlanRequest,
        candidates: list[Candidate],
        baseline: Plan,
    ) -> None:
        """Start the search from the simple plan."""
        unused = list(baseline.sessions)
        slot = timedelta(minutes=request.preferences.slot_minutes)
        for candidate in candidates:
            window = candidate.window
            opening = window.day.start + timedelta(minutes=window.start)
            closing = window.day.start + timedelta(minutes=window.end)
            match = next(
                (
                    s
                    for s in unused
                    if s.task_id == candidate.task.id and opening <= s.start < closing
                ),
                None,
            )
            model.AddHint(candidate.used, match is not None)
            if match:
                unused.remove(match)
                model.AddHint(candidate.slot, (match.start - window.day.start) // slot)
                model.AddHint(candidate.length, match.minutes)
            else:
                model.AddHint(candidate.slot, window.first_slot)
                model.AddHint(candidate.length, 0)

    @staticmethod
    def _hint_from_solution(model: cp_model.CpModel, solver: cp_model.CpSolver) -> None:
        """Every variable, so the next level starts from a complete solution."""
        model.ClearHints()
        for index in range(len(model.Proto().variables)):
            variable = model.GetIntVarFromProtoIndex(index)
            model.AddHint(variable, solver.Value(variable))

    @staticmethod
    def _sessions(
        solver: cp_model.CpSolver, candidates: list[Candidate]
    ) -> list[PlannedSession]:
        sessions = []
        for candidate in candidates:
            if solver.Value(candidate.used):
                offset = timedelta(minutes=solver.Value(candidate.start))
                start = candidate.window.day.start + offset
                end = start + timedelta(minutes=solver.Value(candidate.length))
                sessions.append(PlannedSession(candidate.task.id, start, end))
        return sorted(sessions, key=lambda s: s.start)

    @staticmethod
    def _to_plan(request: PlanRequest, sessions: list[PlannedSession]) -> Plan:
        unscheduled = []
        for task in request.tasks:
            planned = sum(s.minutes for s in sessions if s.task_id == task.id)
            left = task.remaining_minutes - planned
            if left > 0:
                reason = UnscheduledExplainer.reason(request, task)
                unscheduled.append(UnscheduledWork(task.id, left, reason))
        return Plan(tuple(sessions), tuple(unscheduled))
