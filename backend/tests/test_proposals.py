"""Previewing a plan, and what happens when the user answers."""

from datetime import UTC, datetime, timedelta

import pytest

from app.core.scheduling.plan_options import PlanOptions
from app.core.scheduling.types import OptionKind, Plan, PlannedSession, PlanOption
from tests.test_api import API, add_event, add_task

MONDAY = datetime(2027, 1, 4, 7, tzinfo=UTC)


@pytest.fixture
def clock(monkeypatch):
    """Sets what the proposal endpoints treat as now."""

    def set_now(moment):
        monkeypatch.setattr("app.api.v1.endpoints.proposals.utcnow", lambda: moment)

    set_now(MONDAY)
    return set_now


def preview(client):
    response = client.post(f"{API}/plans/preview")
    assert response.status_code == 201, response.text
    return response.json()


def approve(client, proposal, option=0):
    return client.post(
        f"{API}/proposals/{proposal['id']}/approve",
        json={"option_id": proposal["options"][option]["id"]},
    )


def calendar(client):
    return client.get(f"{API}/events").json()


def test_a_preview_leaves_the_calendar_alone(client, clock):
    add_task(client, estimated_minutes=60, deadline="2027-01-08T18:00:00Z")
    proposal = preview(client)
    (option,) = proposal["options"]
    assert (proposal["status"], option["recommended"]) == ("pending", True)
    assert [change["type"] for change in option["changes"]] == ["added"]
    assert option["deadlines"][0]["status"] == "on_track"
    assert calendar(client) == []
    assert client.get(f"{API}/tasks").json()[0]["status"] == "pending"
    assert client.get(f"{API}/proposals/{proposal['id']}").json() == proposal


def test_approving_gives_exactly_the_previewed_calendar(client, clock):
    lecture = add_event(client, title="Lecture")
    add_task(client, estimated_minutes=300, splittable=True, deadline="2027-01-08T18:00:00Z")
    proposal = preview(client)
    assert approve(client, proposal).json()["status"] == "approved"

    planned = [e for e in calendar(client) if e["id"] != lecture["id"]]
    expected = [change["after"] for change in proposal["options"][0]["changes"]]
    assert [{"start": e["start_time"], "end": e["end_time"]} for e in planned] == expected
    assert lecture in calendar(client)
    assert client.get(f"{API}/tasks").json()[0]["status"] == "scheduled"


def test_a_proposal_is_answered_only_once(client, clock):
    add_task(client)
    proposal = preview(client)
    assert approve(client, proposal).status_code == 200
    assert approve(client, proposal).status_code == 409
    assert client.post(f"{API}/proposals/{proposal['id']}/reject").status_code == 409
    assert len(calendar(client)) == 1


def test_rejecting_changes_nothing(client, clock):
    add_task(client)
    proposal = preview(client)
    rejected = client.post(f"{API}/proposals/{proposal['id']}/reject").json()
    assert rejected["status"] == "rejected"
    assert calendar(client) == []
    assert approve(client, proposal).status_code == 409


def test_an_outdated_proposal_is_refused_and_adds_nothing(client, clock):
    add_task(client)
    proposal = preview(client)
    lecture = add_event(client, title="Lecture")
    assert approve(client, proposal).status_code == 409
    assert calendar(client) == [lecture]


def test_a_proposal_whose_time_has_passed_is_refused(client, clock):
    add_task(client, deadline="2027-01-04T20:00:00Z")
    proposal = preview(client)
    clock(MONDAY + timedelta(hours=10))
    assert approve(client, proposal).status_code == 409
    assert calendar(client) == []


def test_a_new_preview_replaces_the_old_one(client, clock):
    add_task(client)
    old = preview(client)
    preview(client)
    assert client.get(f"{API}/proposals/{old['id']}").json()["status"] == "expired"
    assert approve(client, old).status_code == 409


def test_a_tight_week_lets_the_user_choose(client, clock):
    # Twelve hours by Tuesday night, with five allowed a day.
    task = add_task(
        client, estimated_minutes=720, splittable=True, deadline="2027-01-05T21:00:00Z"
    )
    proposal = preview(client)
    longer, normal = proposal["options"]
    assert [longer["id"], normal["id"]] == ["longer_days", "normal_hours"]
    assert not longer["recommended"] and not normal["recommended"]
    assert longer["longer_days"] == {"extra_minutes_per_day": 60, "until": "2027-01-05"}
    assert normal["deadlines"][0]["status"] == "wont_fit"
    assert normal["unscheduled"][0]["minutes"] == 120

    assert approve(client, proposal, option=1).status_code == 200
    # Two hours still have no place, so the task isn't finished being planned.
    assert client.get(f"{API}/tasks").json()[0]["id"] == task["id"]
    assert client.get(f"{API}/tasks").json()[0]["status"] == "pending"


def test_an_exam_on_the_calendar_keeps_other_hard_work_away(client, clock):
    add_event(
        client, "2027-01-05T11:00:00Z", "2027-01-05T13:00:00Z", title="Exam", category="Exam"
    )
    add_task(client, estimated_minutes=120, difficulty=5, deadline="2027-01-08T18:00:00Z")
    (change,) = preview(client)["options"][0]["changes"]
    assert change["after"]["start"] >= "2027-01-05T13:00:00Z"


def test_wrong_requests_get_a_clear_answer(client, clock):
    assert client.post(f"{API}/plans/preview").status_code == 422
    assert client.get(f"{API}/proposals/99").status_code == 404
    add_task(client)
    proposal = preview(client)
    url = f"{API}/proposals/{proposal['id']}/approve"
    assert client.post(url, json={"option_id": "fit_most"}).status_code == 404
    assert client.post(url, json={"option_id": "nonsense"}).status_code == 422


def test_a_plan_that_breaks_a_rule_is_never_suggested(client, clock, monkeypatch):
    task = add_task(client, estimated_minutes=60)
    earlier = preview(client)
    yesterday = MONDAY - timedelta(days=1)
    broken = Plan((PlannedSession(task["id"], yesterday, yesterday + timedelta(hours=1)),))
    monkeypatch.setattr(
        PlanOptions, "build", lambda request: (PlanOption(OptionKind.NORMAL_HOURS, broken),)
    )
    response = client.post(f"{API}/plans/preview")
    assert response.status_code == 500
    assert "broke a scheduling rule" in response.json()["detail"]
    # Nothing was saved, and the earlier suggestion still stands.
    assert client.get(f"{API}/proposals/{earlier['id'] + 1}").status_code == 404
    assert client.get(f"{API}/proposals/{earlier['id']}").json()["status"] == "pending"
