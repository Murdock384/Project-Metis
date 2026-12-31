"""Tells the user how safe each deadline is, with the numbers."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from app.core.scheduling.deadlines import Deadlines
from app.core.scheduling.timeline import Timeline
from app.core.scheduling.types import Plan, PlanRequest


class DeadlineStatus(StrEnum):
    ON_TRACK = "on_track"
    # Fits, but only by working on the day it is due.
    TIGHT = "tight"
    WONT_FIT = "wont_fit"


@dataclass(frozen=True)
class DeadlineOutlook:
    task_id: int
    status: DeadlineStatus
    deadline: datetime
    missing_minutes: int
    # From the end of the last session to the deadline, if everything fits.
    spare_minutes: int | None


class DeadlineReport:
    """Compares a plan with the deadlines it has to meet."""

    @staticmethod
    def build(request: PlanRequest, plan: Plan) -> list[DeadlineOutlook]:
        horizon_end = Timeline.work_days(request)[-1].end
        missing = {entry.task_id: entry.minutes for entry in plan.unscheduled}
        late = Deadlines.due_day_minutes(request, plan)
        report = []
        for task in request.tasks:
            # A later deadline isn't at risk yet, even if there is no room now.
            if task.deadline is None or (task.id in missing and task.deadline > horizon_end):
                continue
            ends = [s.end for s in plan.sessions if s.task_id == task.id]
            # Sessions that stay where they are count too.
            staying = [b for b in request.fixed if b.task_id == task.id]
            ends += [block.end for block in staying]
            uses_due_date = task.id in late or any(
                Deadlines.is_avoidably_late(
                    request, task, block.start.astimezone(request.preferences.tz).date()
                )
                for block in staying
            )
            if task.id in missing:
                status = DeadlineStatus.WONT_FIT
            else:
                status = DeadlineStatus.TIGHT if uses_due_date else DeadlineStatus.ON_TRACK
            spare = None
            if ends and task.id not in missing:
                spare = int((task.deadline - max(ends)).total_seconds() // 60)
            report.append(
                DeadlineOutlook(task.id, status, task.deadline, missing.get(task.id, 0), spare)
            )
        return sorted(report, key=lambda outlook: outlook.deadline)
