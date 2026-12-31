import random
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

import pytest

from app.core.scheduling.baseline import BaselineScheduler
from app.core.scheduling.timeline import Timeline
from app.core.scheduling.types import PlanRequest, PlanTask
from app.core.scheduling.validator import PlanValidator
from evaluation.check import random_request
from evaluation.scenarios import load_scenarios, unmet_expectations

TZ = ZoneInfo("Europe/Warsaw")
SCENARIOS = load_scenarios()


@pytest.mark.parametrize("scenario", SCENARIOS, ids=lambda s: s.name)
def test_baseline_never_breaks_a_hard_rule(scenario):
    assert PlanValidator.validate(scenario.request, BaselineScheduler.plan(scenario.request)) == []


@pytest.mark.parametrize(
    "scenario", [s for s in SCENARIOS if s.needs == "baseline"], ids=lambda s: s.name
)
def test_baseline_meets_the_expectations_it_should(scenario):
    assert unmet_expectations(scenario, BaselineScheduler.plan(scenario.request)) == []


def test_random_plans_are_valid():
    rng = random.Random(1)
    for _ in range(100):
        request = random_request(rng)
        assert PlanValidator.validate(request, BaselineScheduler.plan(request)) == []


def test_working_hours_follow_the_clock_change():
    # Warsaw moves from UTC+1 to UTC+2 on Sunday 28 March 2027.
    request = PlanRequest(now=datetime(2027, 3, 27, 6, tzinfo=TZ), tasks=())
    starts = {day.day: day.start for day in Timeline.work_days(request)}
    assert starts[date(2027, 3, 27)] == datetime(2027, 3, 27, 7, tzinfo=UTC)
    assert starts[date(2027, 3, 28)] == datetime(2027, 3, 28, 6, tzinfo=UTC)


def test_today_is_the_users_today():
    # 23:30 UTC on the 4th is already the 5th in Warsaw.
    request = PlanRequest(
        now=datetime(2027, 1, 4, 23, 30, tzinfo=UTC),
        tasks=(PlanTask(id=1, title="Essay", remaining_minutes=60),),
    )
    (planned,) = BaselineScheduler.plan(request).sessions
    assert planned.start == datetime(2027, 1, 5, 8, tzinfo=TZ)
