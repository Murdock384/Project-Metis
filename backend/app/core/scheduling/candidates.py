"""Builds the places where a session could go, with the hard rules built in."""

from dataclasses import dataclass
from datetime import datetime, timedelta

from ortools.sat.python import cp_model

from app.core.scheduling.timeline import Timeline, WorkDay
from app.core.scheduling.types import (
    SAME_TASK_GAP_MINUTES,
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


class SessionCandidates:
    """Creates the possible sessions of each task and the rules between them."""

    @staticmethod
    def build(
        model: cp_model.CpModel, request: PlanRequest, day_count: int
    ) -> list[Candidate]:
        """Sessions are only offered on the first `day_count` days."""
        days = Timeline.work_days(request)[:day_count]
        candidates: list[Candidate] = []
        for task in request.tasks:
            own = []
            for window in SessionCandidates._windows(request, task, days):
                own += SessionCandidates._in_window(model, request, task, window)
            SessionCandidates._limit_task(model, task, own)
            candidates += own
        SessionCandidates._no_overlap(model, request, candidates)
        SessionCandidates._daily_limit(model, request, days, candidates)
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
        gap = request.preferences.min_break
        busy = [(block.start - gap, block.end + gap) for block in request.fixed]
        not_before = max(request.now, task.earliest_start or request.now)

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
        gap = first.length + SAME_TASK_GAP_MINUTES
        model.Add(second.slot * slot_minutes >= first.start + gap).OnlyEnforceIf(second.used)

    @staticmethod
    def _limit_task(model: cp_model.CpModel, task: PlanTask, own: list[Candidate]) -> None:
        if not own:
            return
        if not task.splittable:
            model.AddAtMostOne(c.used for c in own)
            return
        total = sum(c.length for c in own)
        model.Add(total <= task.remaining_minutes)
        # Only one session may be shorter than the minimum, and only if it
        # finishes the task.
        model.AddAtMostOne(c.is_short for c in own)
        for candidate in own:
            model.Add(total == task.remaining_minutes).OnlyEnforceIf(candidate.is_short)

    @staticmethod
    def _no_overlap(
        model: cp_model.CpModel, request: PlanRequest, candidates: list[Candidate]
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
        for intervals in [*by_day.values(), *by_task_day.values()]:
            model.AddNoOverlap(intervals)

    @staticmethod
    def _interval(model: cp_model.CpModel, candidate: Candidate, gap: int, name: str):
        size = candidate.length + gap
        size_limit = candidate.window.end
        # CP-SAT needs the end as a variable of its own; the interval ties it
        # to start + size.
        end = model.NewIntVar(0, candidate.window.end + gap + size_limit, f"end_{name}")
        return model.NewOptionalIntervalVar(candidate.start, size, end, candidate.used, name)

    @staticmethod
    def _daily_limit(
        model: cp_model.CpModel,
        request: PlanRequest,
        days: list[WorkDay],
        candidates: list[Candidate],
    ) -> None:
        for index, day in enumerate(days):
            lengths = [c.length for c in candidates if c.window.day_index == index]
            if lengths:
                model.Add(sum(lengths) <= Timeline.allowance(day, request))

    @staticmethod
    def _minutes(start: datetime, end: datetime) -> int:
        return int((end - start) / timedelta(minutes=1))
