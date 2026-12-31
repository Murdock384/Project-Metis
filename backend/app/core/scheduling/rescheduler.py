"""Decides which planned sessions have to move, and keeps everything else.

The sessions that stay become fixed time, and the work of those that move goes
back to its task. The scheduler then plans that smaller request as usual.
"""

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import timedelta

from ortools.sat.python import cp_model

from app.core.scheduling.candidates import Candidate, KeptSession, SessionCandidates
from app.core.scheduling.deadlines import Deadlines
from app.core.scheduling.overlap import OverlapRule
from app.core.scheduling.solver import SECONDS_PER_LEVEL, THREADS, MetisScheduler
from app.core.scheduling.timeline import Timeline
from app.core.scheduling.types import (
    CurrentSession,
    FixedBlock,
    PlanRequest,
    PlanTask,
    UnscheduledReason,
)

# Moving fewer sessions matters more than any number of minutes.
PER_MOVE = 10_000
# Moving other sessions can't help these.
HOPELESS = (UnscheduledReason.DEADLINE_PASSED, UnscheduledReason.NEEDS_SPLITTING)


@dataclass(frozen=True)
class Replan:
    """What to plan now, and the sessions whose work is part of it."""

    request: PlanRequest
    released: tuple[CurrentSession, ...] = ()


class Rescheduler:
    """Releases as few planned sessions as possible."""

    @staticmethod
    def release(
        request: PlanRequest,
        current: Sequence[CurrentSession],
        must_move: frozenset[int] = frozenset(),
        seconds_per_level: float = SECONDS_PER_LEVEL,
    ) -> Replan:
        """`request` holds the tasks with only the work that has no place yet,
        and the fixed blocks without the `current` sessions."""
        tasks = {task.id: task for task in request.tasks}
        forced = [
            session
            for session in current
            if session.event_id in must_move
            or Rescheduler._cannot_stay(request, tasks[session.task_id], session)
        ]
        optional = [session for session in current if session not in forced]

        replan = Rescheduler._apply(request, forced, optional)
        if not optional or not replan.request.tasks:
            return replan
        quick = MetisScheduler.plan(
            replan.request, seconds_per_level=seconds_per_level, deadlines_only=True
        )
        if all(entry.reason in HOPELESS for entry in quick.unscheduled):
            return replan

        extra = Rescheduler._fewest_moves(replan.request, optional, tasks, seconds_per_level)
        if not extra:
            return replan
        kept = [session for session in optional if session not in extra]
        return Rescheduler._apply(request, [*forced, *extra], kept)

    @staticmethod
    def keep_all(request: PlanRequest, current: Sequence[CurrentSession]) -> Replan:
        """Only what has no place yet is planned."""
        return Rescheduler._apply(request, (), current)

    @staticmethod
    def _cannot_stay(request: PlanRequest, task: PlanTask, session: CurrentSession) -> bool:
        own = task.model_copy(update={"travel_minutes": session.travel_minutes})
        busy = Timeline.busy_for(request, own)
        if OverlapRule.collides(session.start, session.end, busy):
            return True
        if task.earliest_start and session.start < task.earliest_start:
            return True
        # Once the deadline has passed, moving can't save it.
        return task.deadline is not None and request.now < task.deadline < session.end

    @staticmethod
    def _apply(
        request: PlanRequest,
        released: Sequence[CurrentSession],
        kept: Sequence[CurrentSession],
    ) -> Replan:
        minutes: dict[int, int] = defaultdict(int)
        for session in released:
            minutes[session.task_id] += session.minutes
        titles = {task.id: task.title for task in request.tasks}
        tasks = (
            task.model_copy(
                update={"remaining_minutes": task.remaining_minutes + minutes[task.id]}
            )
            for task in request.tasks
        )
        blocks = tuple(
            FixedBlock(
                title=titles[session.task_id],
                start=session.start,
                end=session.end,
                counts_toward_limit=True,
                task_id=session.task_id,
                travel_minutes=session.travel_minutes,
            )
            for session in kept
        )
        smaller = request.model_copy(
            update={
                "tasks": tuple(task for task in tasks if task.remaining_minutes),
                "fixed": request.fixed + blocks,
            }
        )
        return Replan(smaller, tuple(released))

    @staticmethod
    def _fewest_moves(
        replan: PlanRequest,
        optional: list[CurrentSession],
        tasks: dict[int, PlanTask],
        seconds_per_level: float,
    ) -> list[CurrentSession]:
        """The sessions to move so that as little work as possible is left out.

        Only the need to move is decided here. Where things go is up to the
        scheduler, so comfort plays no part."""
        days = Timeline.work_days(replan)
        inside = [
            (session, index)
            for session in optional
            for index, day in enumerate(days)
            if day.start <= session.start and session.end <= day.end
        ]
        movable = [session for session, _ in inside]
        pool = Rescheduler._pool(replan, movable, tasks)

        model = cp_model.CpModel()
        kept = [
            KeptSession(
                session,
                model.NewBoolVar(f"keep_{session.event_id}"),
                index,
                int((session.start - days[index].start) / timedelta(minutes=1)),
            )
            for session, index in inside
        ]
        candidates = SessionCandidates.build(model, pool, len(days), kept)
        Rescheduler._hint_nothing_moves(model, candidates, kept)

        due = Deadlines.due_tasks(pool)
        other = [task for task in pool.tasks if task not in due]
        levels = [
            Rescheduler._missing(group, candidates, kept)
            for group in [*Deadlines.by_importance(due), other]
        ]
        levels.append(sum((PER_MOVE + k.session.minutes) * (1 - k.keep) for k in kept))

        moved: list[CurrentSession] = []
        for cost in levels:
            model.Minimize(cost)
            solver = cp_model.CpSolver()
            solver.parameters.max_time_in_seconds = seconds_per_level
            solver.parameters.num_workers = THREADS
            if solver.Solve(model) not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
                # Without an answer to every level, moving isn't justified.
                return []
            moved = [k.session for k in kept if not solver.Value(k.keep)]
            model.Add(cost <= round(solver.ObjectiveValue()))
            MetisScheduler.hint_from_solution(model, solver)
        return moved

    @staticmethod
    def _pool(
        replan: PlanRequest, movable: list[CurrentSession], tasks: dict[int, PlanTask]
    ) -> PlanRequest:
        """The request with every movable session's work back in its task."""
        places = {(s.task_id, s.start) for s in movable}
        waiting = {task.id: task.remaining_minutes for task in replan.tasks}
        for session in movable:
            waiting[session.task_id] = waiting.get(session.task_id, 0) + session.minutes
        return replan.model_copy(
            update={
                "tasks": tuple(
                    tasks[task_id].model_copy(update={"remaining_minutes": minutes})
                    for task_id, minutes in sorted(waiting.items())
                ),
                "fixed": tuple(
                    block for block in replan.fixed if (block.task_id, block.start) not in places
                ),
            }
        )

    @staticmethod
    def _missing(
        tasks: list[PlanTask], candidates: list[Candidate], kept: list[KeptSession]
    ) -> cp_model.LinearExprT:
        planned: dict[int, list] = {task.id: [] for task in tasks}
        for candidate in candidates:
            if candidate.task.id in planned:
                planned[candidate.task.id].append(candidate.length)
        for k in kept:
            if k.session.task_id in planned:
                planned[k.session.task_id].append(k.keep * k.session.minutes)
        return sum(
            task.importance * (task.remaining_minutes - sum(planned[task.id])) for task in tasks
        )

    @staticmethod
    def _hint_nothing_moves(
        model: cp_model.CpModel, candidates: list[Candidate], kept: list[KeptSession]
    ) -> None:
        for k in kept:
            model.AddHint(k.keep, 1)
        for candidate in candidates:
            model.AddHint(candidate.used, 0)
            model.AddHint(candidate.slot, candidate.window.first_slot)
            model.AddHint(candidate.length, 0)

