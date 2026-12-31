"""Finds times for drafts: items the user has described but not saved yet."""

from collections.abc import Sequence
from datetime import datetime, timedelta

from app.core.scheduling.overlap import OverlapRule
from app.core.scheduling.solver import MetisScheduler
from app.core.scheduling.types import FixedBlock, Plan, PlanRequest, PlanTask, UnscheduledReason


class DraftPlan:
    """Plans drafts around a calendar in which nothing moves."""

    @staticmethod
    def place(
        calendar: PlanRequest, drafts: Sequence[PlanTask], fixed: Sequence[FixedBlock]
    ) -> Plan:
        """Only the drafts are planned; saved tasks keep waiting."""
        if not drafts:
            return Plan(())
        return MetisScheduler.plan(
            calendar.model_copy(
                update={"tasks": tuple(drafts), "fixed": (*calendar.fixed, *fixed)}
            )
        )

    @staticmethod
    def clash(start: datetime, end: datetime, taken: Sequence[FixedBlock]) -> FixedBlock | None:
        """The first block in the way, trips included."""
        for block in taken:
            travel = timedelta(minutes=block.travel_minutes)
            if OverlapRule.collides(start, end, [(block.start - travel, block.end + travel)]):
                return block
        return None

    @staticmethod
    def unplaced_note(reason: UnscheduledReason, horizon_days: int) -> str:
        return {
            UnscheduledReason.DEADLINE_PASSED: "Its deadline has already passed.",
            UnscheduledReason.NEEDS_SPLITTING: (
                "Longer than you can work on tasks in one day. Try splitting it up."
            ),
            UnscheduledReason.NO_ROOM_BEFORE_DEADLINE: "No free time before its deadline.",
            UnscheduledReason.NO_ROOM_IN_HORIZON: (
                f"No free time in the {horizon_days} days Metis plans ahead."
            ),
        }[reason]
