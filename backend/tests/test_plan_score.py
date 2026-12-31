"""The comfort score, against points worked out by hand."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from app.core.scheduling.plan_score import PlanScorer
from app.core.scheduling.solver import MetisScheduler
from app.core.scheduling.types import (
    Plan,
    PlannedSession,
    PlanPreferences,
    PlanRequest,
    PlanTask,
    PreferredTime,
)

TZ = ZoneInfo("Europe/Warsaw")


def session(day, hour, minutes):
    start = datetime(2027, 1, day, hour, tzinfo=TZ)
    return PlannedSession(1, start, start + timedelta(minutes=minutes))


def test_points_match_a_calculation_by_hand():
    essay = PlanTask(
        id=1,
        title="Essay",
        remaining_minutes=400,
        importance=5,
        difficulty=5,
        splittable=True,
        max_session_minutes=300,
        deadline=datetime(2027, 1, 5, 22, tzinfo=TZ),
    )
    request = PlanRequest(now=datetime(2027, 1, 4, 8, tzinfo=TZ), tasks=(essay,))
    # Monday 09:00-14:00, then Tuesday 19:00-20:20 and 21:00-21:20.
    plan = Plan((session(4, 9, 300), session(5, 19, 80), session(5, 21, 20)))
    score = PlanScorer.score(request, plan)

    assert score.unfocused_minutes == 120 + 80 + 20
    assert score.evening_minutes == 20 + 20
    assert score.lost.focus == 220 * 2 * 6
    assert score.lost.evening == 40 * 2 * 4
    assert score.lost.slack == 100 * 5 * 4
    # Two extra sessions, one of them under 30 minutes.
    assert score.lost.scraps == 3 * 300
    assert score.lost.crowding == 60 * 5
    # Tuesday is a day later; then the quarter hours since 08:00, times five.
    assert score.lost.timing == 100 * 2 + 5 * (4 + 44 + 52)


def test_an_empty_request_is_perfect():
    request = PlanRequest(now=datetime(2027, 1, 4, 8, tzinfo=TZ), tasks=())
    assert PlanScorer.score(request, Plan(())).percent == 100


def planned_hour(**values):
    preferences = values.pop("preferences", PlanPreferences())
    now = values.pop("now", datetime(2027, 1, 4, 8, tzinfo=TZ))
    task = PlanTask(id=1, title="Gym", remaining_minutes=60, **values)
    request = PlanRequest(now=now, tasks=(task,), preferences=preferences)
    (planned,) = MetisScheduler.plan(request).sessions
    start = planned.start.astimezone(TZ)
    return start.day, start.hour


def test_work_goes_in_the_part_of_the_day_the_user_asked_for():
    assert planned_hour(preferred_time="afternoon") == (4, 12)
    assert planned_hour(preferred_time="evening") == (4, 17)
    # Also for hard work, which otherwise goes in the focus hours.
    assert planned_hour(preferred_time="evening", difficulty=5) == (4, 17)
    # This morning is over, so the next one.
    noon = datetime(2027, 1, 4, 13, tzinfo=TZ)
    assert planned_hour(preferred_time="morning", now=noon) == (5, 8)


def test_the_part_of_the_day_never_costs_a_deadline():
    deadline = datetime(2027, 1, 4, 12, tzinfo=TZ)
    assert planned_hour(preferred_time="evening", deadline=deadline)[0] == 4


def test_a_part_of_the_day_outside_working_hours_is_ignored():
    office = PlanPreferences(work_end_hour=17)
    assert planned_hour(preferred_time="evening", preferences=office) == (4, 8)


def test_another_time_of_day_costs_points_per_session():
    gym = PlanTask(
        id=1, title="Gym", remaining_minutes=60, preferred_time=PreferredTime.EVENING
    )
    request = PlanRequest(now=datetime(2027, 1, 4, 8, tzinfo=TZ), tasks=(gym,))
    assert PlanScorer.score(request, Plan((session(4, 9, 60),))).lost.preferred_time == 400
    assert PlanScorer.score(request, Plan((session(4, 17, 60),))).lost.preferred_time == 0
