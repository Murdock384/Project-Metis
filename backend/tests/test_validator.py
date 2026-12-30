"""Each hard rule must be caught when a plan breaks it."""

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from app.core.scheduling.types import (
    FixedBlock,
    LongerDays,
    Plan,
    PlannedSession,
    PlanPreferences,
    PlanRequest,
    PlanTask,
    UnscheduledReason,
    UnscheduledWork,
)
from app.core.scheduling.validator import PlanValidator

TZ = ZoneInfo("Europe/Warsaw")


def at(hour, minute=0, day=4):
    return datetime(2027, 1, day, hour, minute, tzinfo=TZ)


def changed(model, **changes):
    """A copy with some fields changed. Unlike `model_copy`, it is validated."""
    return type(model)(**{**dict(model), **changes})


def session(start, minutes=60, task_id=1):
    return PlannedSession(task_id, start, start + timedelta(minutes=minutes))


TASK = PlanTask(id=1, title="Essay", remaining_minutes=60)
SPLIT = changed(TASK, remaining_minutes=120, splittable=True, max_session_minutes=60)
REQUEST = PlanRequest(
    now=at(9),
    tasks=(TASK,),
    fixed=(FixedBlock(title="Lecture", start=at(12), end=at(14)),),
    preferences=PlanPreferences(min_break_minutes=15),
)


def rules(plan_sessions, unscheduled=(), **changes):
    preferences = changed(REQUEST.preferences, **changes.pop("preferences", {}))
    request = changed(REQUEST, preferences=preferences, **changes)
    plan = Plan(tuple(plan_sessions), tuple(unscheduled))
    return {v.rule for v in PlanValidator.validate(request, plan)}


def test_a_correct_plan_has_no_violations():
    assert rules([session(at(10))]) == set()


@pytest.mark.parametrize(
    ("expected", "sessions", "changes"),
    [
        ("past", [session(at(8, 30))], {}),
        ("work_hours", [session(at(21, 30))], {}),
        ("work_hours", [session(at(7, day=5))], {}),
        ("horizon", [session(at(10, day=20))], {}),
        ("overlap", [session(at(11, 30))], {}),
        ("break", [session(at(10, 50))], {}),
        ("break", [session(at(14, 5))], {}),
        ("earliest_start", [session(at(10))], {"tasks": (changed(TASK, earliest_start=at(15)),)}),
        ("deadline", [session(at(10))], {"tasks": (changed(TASK, deadline=at(10, 30)),)}),
        ("daily_limit", [session(at(10))], {"preferences": {"max_daily_minutes": 50}}),
        ("daily_limit", [session(at(10))], {
            "preferences": {"max_daily_minutes": 170},
            "fixed": (changed(REQUEST.fixed[0], counts_toward_limit=True),),
        }),
        # The nine-hour event leaves one hour of a ten-hour day.
        ("daily_limit", [session(at(8, day=5), 120)], {
            "tasks": (changed(TASK, remaining_minutes=120),),
            "fixed": (FixedBlock(title="Trip", start=at(11, day=5), end=at(20, day=5)),),
            "preferences": {"max_daily_minutes": 60},
            "longer_days": LongerDays(extra_minutes=240, until=date(2027, 1, 5)),
        }),
        ("accounting", [], {}),
        ("accounting", [session(at(10), 45)], {"tasks": (changed(TASK, splittable=True),)}),
        ("splitting", [session(at(9), 30), session(at(10), 30)], {}),
        ("unknown_task", [session(at(10)), session(at(15), task_id=99)], {}),
        ("session_length", [session(at(9), 120)], {"tasks": (SPLIT,)}),
        ("session_length", [session(at(9), 20)], {"tasks": (SPLIT,)}),
        ("break", [session(at(9)), session(at(10, 5))], {
            "tasks": (SPLIT,), "preferences": {"min_break_minutes": 0},
        }),
        ("overlap", [session(at(9)), session(at(9, 30))], {"tasks": (SPLIT,)}),
    ],
)
def test_broken_rules_are_caught(expected, sessions, changes):
    assert expected in rules(sessions, **changes)


def test_commitments_do_not_use_up_the_daily_limit():
    assert rules([session(at(10))], preferences={"max_daily_minutes": 60}) == set()


def test_unfinished_work_is_fine_when_it_is_reported():
    left_out = UnscheduledWork(1, 60, UnscheduledReason.NO_ROOM_IN_HORIZON)
    assert rules([], [left_out]) == set()


def test_times_without_a_timezone_are_refused():
    with pytest.raises(ValueError, match="timezone"):
        PlanRequest(now=datetime(2027, 1, 4, 9), tasks=())
