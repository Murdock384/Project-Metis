"""Builds the places where a session could go, with the hard rules built in."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from ortools.sat.python import cp_model

from app.core.scheduling.timeline import Timeline, WorkDay
from app.core.scheduling.types import (
    SAME_TASK_GAP_MINUTES,
    CurrentSession,
    PlannedSession,
    PlanRequest,
    PlanTask,
)


@dataclass(frozen=True)
class Window:
    """A free stretch inside one working day. Offsets are minutes from the
    start of that day; `first_slot` is the first usable slot boundary."""

    day_index: int
    day: WorkDay
    start: int
    end: int
    first_slot: int


@dataclass(frozen=True)
class Candidate:
    """A possible session: the model decides whether it exists, when and how long."""

    task: PlanTask
    window: Window
    used: cp_model.IntVar
    slot: cp_model.IntVar
    start: cp_model.LinearExprT
    length: cp_model.IntVar
    is_short: cp_model.IntVar


@dataclass(frozen=True)
class KeptSession:
    """A session already planned: the model decides whether it stays."""

    session: CurrentSession
    keep: cp_model.IntVar
    day_index: int
    # Minutes from the start of that day.
    start: int


class SessionCandidates:
    """Creates the possible sessions of each task and the rules between them."""

    @staticmethod
    def build(
        model: cp_model.CpModel,
        request: PlanRequest,
        day_count: int,
        kept: Sequence[KeptSession] = (),
    ) -> list[Candidate]:
        """Sessions are only offered on the first `day_count` days."""
        days = Timeline.work_days(request)[:day_count]
        candidates: list[Candidate] = []
        for task in request.tasks:
            own = []
            for window in SessionCandidates._windows(request, task, days):
                own += SessionCandidates._in_window(model, request, task, window)
            SessionCandidates._limit_task(
                model, task, own, [k for k in kept if k.session.task_id == task.id]
            )
            candidates += own
        SessionCandidates._no_overlap(model, request, candidates, kept)
        SessionCandidates._daily_limit(model, request, days, candidates, kept)
        return candidates

    @staticmethod
    def sessions(
        solver: cp_model.CpSolver, candidates: list[Candidate]
    ) -> list[PlannedSession]:
        """The sessions the solver chose."""
        sessions = []
        for candidate in candidates:
            if solver.Value(candidate.used):
                offset = timedelta(minutes=solver.Value(candidate.start))
                start = candidate.window.day.start + offset
                end = start + timedelta(minutes=solver.Value(candidate.length))
                sessions.append(PlannedSession(candidate.task.id, start, end))
        return sorted(sessions, key=lambda s: s.start)

    @staticmethod
    def _windows(request: PlanRequest, task: PlanTask, days: list[WorkDay]) -> list[Window]:
        busy = Timeline.busy_for(request, task)
        not_before = Timeline.earliest_start(request, task)

        windows = []
        for index, day in enumerate(days):
            latest = min(day.end, task.deadline) if task.deadline else day.end
            for start, end in Timeline.free_intervals(max(day.start, not_before), latest, busy):
                slot_start = day.next_slot(start)
                if slot_start < end:
                    windows.append(
                        Window(
                            index,
                            day,
                            SessionCandidates._minutes(day.start, slot_start),
                            SessionCandidates._minutes(day.start, end),
                            (slot_start - day.start) // day.slot,
                        )
                    )
        return windows

    @staticmethod
    def _in_window(
        model: cp_model.CpModel, request: PlanRequest, task: PlanTask, window: Window
    ) -> list[Candidate]:
        slot_minutes = request.preferences.slot_minutes
        room = window.end - window.start
        remaining = task.remaining_minutes
        if task.splittable:
            longest = min(task.max_session_minutes, remaining, room)
            shortest = min(task.min_session_minutes, remaining)
            # Enough to finish the task here, plus one for flexibility.
            count = min(
                -(-remaining // task.max_session_minutes) + 1,
                room // (shortest + SAME_TASK_GAP_MINUTES) + 1,
            )
            lengths = SessionCandidates._lengths(task, longest, slot_minutes)
        elif remaining <= room:
            count, lengths = 1, [remaining]
        else:
            return []

        made: list[Candidate] = []
        for number in range(count):
            name = f"{task.id}_{window.day_index}_{window.start}_{number}"
            used = model.NewBoolVar(f"used_{name}")
            last_slot = (window.end - min(lengths)) // slot_minutes
            if last_slot < window.first_slot:
                break
            slot = model.NewIntVar(window.first_slot, last_slot, f"slot_{name}")
            length = model.NewIntVarFromDomain(
                cp_model.Domain.FromValues([0, *lengths]), f"length_{name}"
            )
            start = slot * slot_minutes
            model.Add(length >= 1).OnlyEnforceIf(used)
            model.Add(length == 0).OnlyEnforceIf(used.Not())
            model.Add(slot == window.first_slot).OnlyEnforceIf(used.Not())
            model.Add(start + length <= window.end).OnlyEnforceIf(used)
            is_short = model.NewBoolVar(f"short_{name}")
            if task.splittable:
                full = min(task.min_session_minutes, task.max_session_minutes)
                model.Add(length >= full).OnlyEnforceIf([used, is_short.Not()])
                model.AddImplication(is_short, used)
            candidate = Candidate(task, window, used, slot, start, length, is_short)
            if made:
                SessionCandidates._order(model, made[-1], candidate, slot_minutes)
            made.append(candidate)
        return made

    @staticmethod
    def _lengths(task: PlanTask, longest: int, slot_minutes: int) -> list[int]:
        """Round lengths, plus those that leave a whole number of slots over."""
        odd = task.remaining_minutes % slot_minutes
        lengths = {v for v in range(1, longest + 1) if v % slot_minutes in (0, odd)}
        lengths |= {longest, min(task.min_session_minutes, longest)}
        return sorted(lengths)

    @staticmethod
    def _order(
        model: cp_model.CpModel, first: Candidate, second: Candidate, slot_minutes: int
    ) -> None:
        """Interchangeable sessions are used in order, which shortens the search."""
        model.AddImplication(second.used, first.used)
        gap = first.length + SAME_TASK_GAP_MINUTES + 2 * first.task.travel_minutes
        model.Add(second.slot * slot_minutes >= first.start + gap).OnlyEnforceIf(second.used)

    @staticmethod
    def _limit_task(
        model: cp_model.CpModel,
        task: PlanTask,
        own: list[Candidate],
        kept: list[KeptSession],
    ) -> None:
        if not own:
            return
        if not task.splittable:
            model.AddAtMostOne([*(c.used for c in own), *(k.keep for k in kept)])
            return
        total = sum(c.length for c in own) + sum(k.keep * k.session.minutes for k in kept)
        model.Add(total <= task.remaining_minutes)
        # Only one session may be shorter than the minimum, and only if it
        # finishes the task.
        model.AddAtMostOne(c.is_short for c in own)
        for candidate in own:
            model.Add(total == task.remaining_minutes).OnlyEnforceIf(candidate.is_short)

    @staticmethod
    def _no_overlap(
        model: cp_model.CpModel,
        request: PlanRequest,
        candidates: list[Candidate],
        kept: Sequence[KeptSession],
    ) -> None:
        break_minutes = request.preferences.min_break_minutes
        same_task_minutes = max(break_minutes, SAME_TASK_GAP_MINUTES)
        by_day: dict[int, list] = {}
        by_task_day: dict[tuple[int, int], list] = {}
        for index, candidate in enumerate(candidates):
            day = candidate.window.day_index
            key = (candidate.task.id, day)
            by_day.setdefault(day, []).append(
                SessionCandidates._interval(model, candidate, break_minutes, f"all_{index}")
            )
            by_task_day.setdefault(key, []).append(
                SessionCandidates._interval(model, candidate, same_task_minutes, f"own_{index}")
            )
        for index, k in enumerate(kept):
            travel = k.session.travel_minutes
            for intervals, gap in (
                (by_day.setdefault(k.day_index, []), break_minutes),
                (
                    by_task_day.setdefault((k.session.task_id, k.day_index), []),
                    same_task_minutes,
                ),
            ):
                intervals.append(
                    model.NewOptionalFixedSizeIntervalVar(
                        k.start - travel,
                        k.session.minutes + 2 * travel + gap,
                        k.keep,
                        f"kept_{index}_{gap}",
                    )
                )
        for intervals in [*by_day.values(), *by_task_day.values()]:
            model.AddNoOverlap(intervals)

    @staticmethod
    def _interval(model: cp_model.CpModel, candidate: Candidate, gap: int, name: str):
        travel = candidate.task.travel_minutes
        size = candidate.length + 2 * travel + gap
        size_limit = candidate.window.end
        # CP-SAT needs the end as a variable of its own; the interval ties it
        # to start + size.
        end = model.NewIntVar(0, candidate.window.end + gap + travel + size_limit, f"end_{name}")
        start = candidate.start - travel
        return model.NewOptionalIntervalVar(start, size, end, candidate.used, name)

    @staticmethod
    def _daily_limit(
        model: cp_model.CpModel,
        request: PlanRequest,
        days: list[WorkDay],
        candidates: list[Candidate],
        kept: Sequence[KeptSession],
    ) -> None:
        for index, day in enumerate(days):
            lengths = [c.length for c in candidates if c.window.day_index == index]
            if not lengths:
                continue
            allowance = Timeline.allowance(day, request)
            staying = [k for k in kept if k.day_index == index]
            total = sum(lengths) + sum(k.keep * k.session.minutes for k in staying)
            if sum(k.session.minutes for k in staying) <= allowance:
                model.Add(total <= allowance)
                continue
            # The user agreed to a longer day earlier. That may stay, but
            # nothing can be added to it.
            adds_work = model.NewBoolVar(f"adds_work_{index}")
            model.Add(sum(lengths) == 0).OnlyEnforceIf(adds_work.Not())
            model.Add(total <= allowance).OnlyEnforceIf(adds_work)

    @staticmethod
    def _minutes(start: datetime, end: datetime) -> int:
        return int((end - start) / timedelta(minutes=1))
