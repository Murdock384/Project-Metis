"""Compares a new plan with the sessions it replaces."""

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from app.core.scheduling.types import CurrentSession, Plan, PlannedSession


class ChangeType(StrEnum):
    ADDED = "added"
    MOVED = "moved"
    # Same start, different length.
    RESIZED = "resized"
    REMOVED = "removed"


@dataclass(frozen=True)
class SessionChange:
    type: ChangeType
    task_id: int
    before: CurrentSession | None
    after: PlannedSession | None


class PlanDiff:
    """Turns a plan into the fewest changes to the calendar."""

    @staticmethod
    def build(released: Sequence[CurrentSession], plan: Plan) -> list[SessionChange]:
        old: dict[int, list[CurrentSession]] = defaultdict(list)
        new: dict[int, list[PlannedSession]] = defaultdict(list)
        for session in released:
            old[session.task_id].append(session)
        for session in plan.sessions:
            new[session.task_id].append(session)

        changes = []
        for task_id in old.keys() | new.keys():
            changes += PlanDiff._for_task(task_id, old[task_id], new[task_id])
        return sorted(changes, key=lambda c: (c.after or c.before).start)

    @staticmethod
    def _for_task(
        task_id: int, old: list[CurrentSession], new: list[PlannedSession]
    ) -> list[SessionChange]:
        def times(session) -> tuple:
            return session.start, session.end

        same = {times(s) for s in old} & {times(s) for s in new}
        old = sorted((s for s in old if times(s) not in same), key=times)
        new = sorted((s for s in new if times(s) not in same), key=times)

        changes = []
        # Pair what is most alike first: the same start, then the same length.
        for alike in (lambda s: s.start, lambda s: s.minutes, lambda s: None):
            for before in list(old):
                after = next((s for s in new if alike(s) == alike(before)), None)
                if after is None:
                    continue
                resized = after.start == before.start
                kind = ChangeType.RESIZED if resized else ChangeType.MOVED
                changes.append(SessionChange(kind, task_id, before, after))
                old.remove(before)
                new.remove(after)
        changes += [SessionChange(ChangeType.REMOVED, task_id, s, None) for s in old]
        changes += [SessionChange(ChangeType.ADDED, task_id, None, s) for s in new]
        return changes
