"""Improves a finished plan by re-placing a few tasks at a time.

The full problem is too big to finish in a few seconds, so the solver can stop
at a plan with obvious flaws. With only a few tasks free, it finds the best
places exactly.
"""

import random
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from ortools.sat.python import cp_model

from app.core.scheduling.candidates import SessionCandidates
from app.core.scheduling.day_quality import DayQuality
from app.core.scheduling.deadlines import Deadlines
from app.core.scheduling.plan_score import ComfortRules, PlanScorer
from app.core.scheduling.timeline import Timeline
from app.core.scheduling.types import FixedBlock, Plan, PlannedSession, PlanRequest

ROUNDS = 8
TRIES_PER_ROUND = 8
# Rounds in a row without an improvement.
GIVE_UP_AFTER = 2
TASKS_AT_ONCE = 3
SECONDS_PER_TRY = 0.4


class PlanPolisher:
    """Moves sessions to better places without changing what gets done."""

    @staticmethod
    def polish(
        request: PlanRequest, plan: Plan, day_count: int, rounds: int = ROUNDS
    ) -> Plan:
        planned = sorted({session.task_id for session in plan.sessions})
        if not planned:
            return plan
        # A fixed seed, so that chance doesn't add to the differences between runs.
        rng = random.Random(0)
        # In a small plan, half the tasks at a time: more is the whole problem again.
        size = min(TASKS_AT_ONCE, max(1, len(planned) // 2))
        unlucky = 0
        tries = 1 if size == len(planned) else TRIES_PER_ROUND
        with ThreadPoolExecutor(max_workers=TRIES_PER_ROUND) as pool:
            for _ in range(1 if tries == 1 else rounds):
                groups = {tuple(sorted(rng.sample(planned, size))) for _ in range(tries)}
                found = pool.map(
                    lambda group, current=plan: PlanPolisher._replace(
                        request, current, set(group), day_count
                    ),
                    sorted(groups),
                )
                # On a tie, `min` keeps the first.
                best = min((plan, *found), key=lambda p: PlanPolisher._rank(request, p))
                unlucky = unlucky + 1 if best is plan else 0
                plan = best
                if unlucky == GIVE_UP_AFTER:
                    break
        return plan

    @staticmethod
    def _rank(request: PlanRequest, plan: Plan) -> tuple[int, ...]:
        """The scheduler's own order, for plans that do the same work."""
        score = PlanScorer.score(request, plan)
        if request.longer_days:
            due_day = Deadlines.outcome(request, plan)[-1]
            strict = (due_day, PlanPolisher._extra_minutes(request, plan))
        else:
            strict = ()
        return (*strict, score.short_sessions, score.lost.total)

    @staticmethod
    def _extra_minutes(request: PlanRequest, plan: Plan) -> int:
        """Work beyond the user's own daily limit."""
        worked: Counter = Counter()
        for session in plan.sessions:
            worked[session.start.astimezone(request.preferences.tz).date()] += session.minutes
        return sum(
            max(0, worked[day.day] - Timeline.normal_allowance(day, request))
            for day in Timeline.work_days(request)
        )

    @staticmethod
    def _replace(request: PlanRequest, plan: Plan, free: set[int], day_count: int) -> Plan:
        """The plan with the `free` tasks placed again around everything else."""
        kept = tuple(s for s in plan.sessions if s.task_id not in free)
        travel = {task.id: task.travel_minutes for task in request.tasks}
        minutes: Counter = Counter()
        for session in plan.sessions:
            minutes[session.task_id] += session.minutes
        smaller = request.model_copy(
            update={
                "tasks": tuple(
                    task.model_copy(update={"remaining_minutes": minutes[task.id]})
                    for task in request.tasks
                    if task.id in free
                ),
                "fixed": request.fixed
                + tuple(
                    FixedBlock(
                        title="",
                        start=s.start,
                        end=s.end,
                        counts_toward_limit=True,
                        travel_minutes=travel[s.task_id],
                    )
                    for s in kept
                ),
            }
        )
        model = cp_model.CpModel()
        candidates = SessionCandidates.build(model, smaller, day_count)
        for task in smaller.tasks:
            own = [c.length for c in candidates if c.task.id == task.id]
            model.Add(sum(own) == task.remaining_minutes)
        for candidate in candidates:
            if ComfortRules.short_limit(candidate.task) and not PlanPolisher._has_short(
                plan, candidate.task.id, candidate.task.min_session_minutes
            ):
                model.Add(candidate.is_short == 0)
        model.Minimize(DayQuality.cost(model, smaller, candidates))
        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = SECONDS_PER_TRY
        solver.parameters.num_workers = 1
        if solver.Solve(model) not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            return plan
        placed: list[PlannedSession] = SessionCandidates.sessions(solver, candidates)
        sessions = sorted((*kept, *placed), key=lambda s: s.start)
        return Plan(tuple(sessions), plan.unscheduled)

    @staticmethod
    def _has_short(plan: Plan, task_id: int, minimum: int) -> bool:
        return any(s.task_id == task_id and s.minutes < minimum for s in plan.sessions)
