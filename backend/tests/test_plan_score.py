"""The comfort score, against points worked out by hand."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from app.core.scheduling.plan_score import PlanScorer
from app.core.scheduling.types import Plan, PlannedSession, PlanRequest, PlanTask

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
