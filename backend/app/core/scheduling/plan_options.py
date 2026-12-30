"""Finds the plans worth showing the user when time is tight."""

from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date

from app.core.scheduling.deadlines import Deadlines
from app.core.scheduling.solver import SECONDS_PER_LEVEL, THREADS, MetisScheduler
from app.core.scheduling.timeline import Timeline
from app.core.scheduling.types import (
    MOST_TASK_MINUTES,
    LongerDays,
    OptionKind,
    Plan,
    PlanOption,
    PlanRequest,
    PlanStrategy,
)

STEP_MINUTES = 60
SIDE_BY_SIDE = 4
QUICK_THREADS = 4


class PlanOptions:
    """One plan when there is time enough, otherwise the choices the user has."""

    @staticmethod
    def build(
        request: PlanRequest, seconds_per_level: float = SECONDS_PER_LEVEL
    ) -> tuple[PlanOption, ...]:
        """`request` must describe the user's normal days."""
        with ThreadPoolExecutor(max_workers=1) as pool:
            normal = pool.submit(PlanOptions._within_limit, request, seconds_per_level)
            # Meanwhile. A comfortable plan may choose to use a due date, so
            # whether the week is tight is judged on the earliest finish possible.
            earliest = MetisScheduler.plan(
                request, PlanStrategy.PROTECT_IMPORTANT, seconds_per_level, deadlines_only=True
            )
            longer = None
            tight_until = Deadlines.last_tight_date(request, earliest)
            if tight_until:
                longer = PlanOptions._longer_days(
                    request, earliest, tight_until, seconds_per_level
                )
            options = normal.result()
        if longer:
            options.insert(0, longer)
        return tuple(options)

    @staticmethod
    def _within_limit(request: PlanRequest, seconds_per_level: float) -> list[PlanOption]:
        protect = MetisScheduler.plan(
            request, PlanStrategy.PROTECT_IMPORTANT, seconds_per_level
        )
        left_out = Deadlines.missing_by_importance(request, protect)
        if any(left_out):
            # Often the same work is left out, so look before planning in full.
            quick = MetisScheduler.plan(
                request, PlanStrategy.FIT_MOST, seconds_per_level, deadlines_only=True
            )
            if Deadlines.missing_by_importance(request, quick) != left_out:
                fit_most = MetisScheduler.plan(request, PlanStrategy.FIT_MOST, seconds_per_level)
                return [
                    PlanOption(OptionKind.PROTECT_IMPORTANT, protect),
                    PlanOption(OptionKind.FIT_MOST, fit_most),
                ]
        return [PlanOption(OptionKind.NORMAL_HOURS, protect)]

    @staticmethod
    def _longer_days(
        request: PlanRequest, normal: Plan, until: date, seconds_per_level: float
    ) -> PlanOption | None:
        room = MOST_TASK_MINUTES - request.preferences.max_daily_minutes
        steps = range(STEP_MINUTES, room + 1, STEP_MINUTES)
        if not steps:
            return None

        def attempt(extra: int, deadlines_only: bool) -> tuple[PlanRequest, Plan]:
            longer = LongerDays(extra_minutes=extra, until=until)
            allowed = request.model_copy(update={"longer_days": longer})
            plan = MetisScheduler.plan(
                allowed,
                PlanStrategy.PROTECT_IMPORTANT,
                seconds_per_level,
                deadlines_only,
                threads=QUICK_THREADS if deadlines_only else THREADS,
            )
            return allowed, plan

        def outcome(extra: int) -> tuple[int, ...]:
            return Deadlines.outcome(*attempt(extra, deadlines_only=True))

        # The attempts are independent, so they run side by side.
        with ThreadPoolExecutor(max_workers=SIDE_BY_SIDE) as pool:
            outcomes = list(pool.map(outcome, steps))
        best = min(outcomes)
        if best >= Deadlines.outcome(request, normal):
            return None
        extra = steps[outcomes.index(best)]
        allowed, plan = attempt(extra, deadlines_only=False)
        last_day = PlanOptions._last_longer_day(allowed, plan)
        if last_day is None or Deadlines.outcome(allowed, plan) >= Deadlines.outcome(
            request, normal
        ):
            return None
        longer = LongerDays(extra_minutes=extra, until=last_day)
        return PlanOption(OptionKind.LONGER_DAYS, plan, longer)

    @staticmethod
    def _last_longer_day(request: PlanRequest, plan: Plan) -> date | None:
        """The last day that really goes over the user's limit."""
        tz = request.preferences.tz
        planned: dict[date, int] = defaultdict(int)
        for session in plan.sessions:
            planned[session.start.astimezone(tz).date()] += session.minutes
        longer = [
            day.day
            for day in Timeline.work_days(request)
            if planned[day.day] > Timeline.normal_allowance(day, request)
        ]
        return max(longer, default=None)
