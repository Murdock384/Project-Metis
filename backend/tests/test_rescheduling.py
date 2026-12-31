"""Missed and unfinished sessions, and plans that change an existing calendar."""

from datetime import UTC, datetime, timedelta

import pytest

from app.clock import travel_to
from tests.test_api import API, add_event, add_task, parsed
from tests.test_proposals import approve, calendar, preview

MONDAY = datetime(2027, 1, 4, 7, tzinfo=UTC)  # 08:00 in Warsaw
FRIDAY = "2027-01-08T18:00:00Z"


@pytest.fixture(autouse=True)
def at_monday_morning():
    travel_to(MONDAY)
    yield
    travel_to(None)


def plan_one(client, **task):
    """A task with its sessions approved. Returns the sessions, in order."""
    add_task(client, **{"estimated_minutes": 90, "deadline": FRIDAY, **task})
    assert approve(client, preview(client)).status_code == 200
    return [e for e in calendar(client) if e["task_id"]]


def check_in(client, event, outcome, **extra):
    return client.post(f"{API}/events/{event['id']}/check-in", json={"outcome": outcome, **extra})


def only_task(client):
    return client.get(f"{API}/tasks").json()[0]


def test_status_follows_the_clock(client):
    (session,) = plan_one(client)
    start, end = parsed(session["start_time"]), parsed(session["end_time"])
    for moment, status, source in (
        (start + timedelta(minutes=10), "planned", None),
        (start + timedelta(minutes=46), "needs_check_in", None),
        (end + timedelta(minutes=29), "needs_check_in", None),
        (end + timedelta(minutes=31), "missed", "assumed"),
    ):
        travel_to(moment)
        (event,) = calendar(client)
        assert (event["status"], event["outcome_source"]) == (status, source)

    # Correcting it afterwards.
    result = check_in(client, session, "done").json()
    assert (result["event"]["status"], result["event"]["outcome_source"]) == ("completed", "user")
    assert (result["task_status"], result["waiting_minutes"]) == ("done", 0)
    assert check_in(client, session, "missed").json()["waiting_minutes"] == 90


def test_starting_stops_the_question_until_the_end(client):
    (session,) = plan_one(client)
    url = f"{API}/events/{session['id']}/start"
    start = parsed(session["start_time"])
    travel_to(start)
    assert client.post(url).json()["status"] == "in_progress"
    travel_to(start + timedelta(minutes=60))
    assert calendar(client)[0]["status"] == "in_progress"
    travel_to(start + timedelta(minutes=95))
    assert calendar(client)[0]["status"] == "needs_check_in"
    travel_to(start + timedelta(hours=5))
    assert client.post(url).status_code == 409


def test_only_the_unfinished_part_is_planned_again(client):
    (session,) = plan_one(client)
    travel_to(parsed(session["end_time"]))
    result = check_in(client, session, "partial", completed_minutes=30).json()
    assert (result["task_status"], result["waiting_minutes"]) == ("pending", 60)

    proposal = preview(client)
    assert proposal["trigger"] == "missed_session"
    (change,) = proposal["options"][0]["changes"]
    assert change["type"] == "added"
    length = parsed(change["after"]["end"]) - parsed(change["after"]["start"])
    assert length == timedelta(minutes=60)
    assert approve(client, proposal).status_code == 200
    assert only_task(client)["completed_minutes"] == 30
    assert only_task(client)["status"] == "scheduled"
    # What was done stays on the calendar.
    assert [e["status"] for e in calendar(client)] == ["partial", "planned"]


def test_a_missed_session_is_planned_again_and_the_rest_stays(client):
    sessions = plan_one(client, estimated_minutes=360, splittable=True)
    travel_to(parsed(sessions[0]["end_time"]) + timedelta(hours=1))
    proposal = preview(client)
    changes = proposal["options"][0]["changes"]
    assert {change["type"] for change in changes} == {"added"}
    assert approve(client, proposal).status_code == 200
    after = {e["id"]: e["start_time"] for e in calendar(client)}
    assert all(after[s["id"]] == s["start_time"] for s in sessions)


def test_an_appointment_on_planned_work_moves_only_that_session(client):
    (session,) = plan_one(client)
    dentist = add_event(client, session["start_time"], session["end_time"], title="Dentist")
    proposal = preview(client)
    assert proposal["trigger"] == "plan_changed"
    (change,) = proposal["options"][0]["changes"]
    assert (change["type"], change["event_id"]) == ("moved", session["id"])
    assert change["before"]["start"] == session["start_time"]

    assert approve(client, proposal).status_code == 200
    events = {e["id"]: e for e in calendar(client)}
    assert events[dentist["id"]] == dentist
    assert events[session["id"]]["start_time"] == change["after"]["start"]
    assert len(events) == 2
    assert client.post(f"{API}/plans/preview").status_code == 422


def test_pinned_sessions_never_move(client):
    (session,) = plan_one(client)
    client.patch(f"{API}/events/{session['id']}", json={"pinned": True})
    add_event(client, session["start_time"], session["end_time"], title="Dentist")
    assert client.post(f"{API}/plans/preview").status_code == 422


def options_for(client, event):
    response = client.post(f"{API}/events/{event['id']}/reschedule-options")
    assert response.status_code == 201, response.text
    return {option["id"]: option for option in response.json()["options"]}, response.json()


def test_choices_for_one_session(client):
    (session,) = plan_one(client, estimated_minutes=120, splittable=True)
    travel_to(parsed(session["end_time"]) + timedelta(hours=2, minutes=3))
    options, proposal = options_for(client, session)
    assert list(options) == ["later_today", "small_start", "postpone"]
    assert not any(option["recommended"] for option in options.values())
    today = session["start_time"][:10]
    assert options["later_today"]["changes"][0]["after"]["start"][:10] == today
    assert options["postpone"]["changes"][0]["after"]["start"][:10] > today
    first, rest = options["small_start"]["changes"]
    assert parsed(first["after"]["end"]) - parsed(first["after"]["start"]) == timedelta(minutes=30)
    assert rest["after"]["start"] > first["after"]["end"]

    assert approve(client, proposal, option=2).status_code == 200
    assert only_task(client)["status"] == "scheduled"
    assert client.post(f"{API}/events/{session['id']}/reschedule-options").status_code == 422


def test_later_today_needs_room_today(client):
    (session,) = plan_one(client)
    add_event(client, "2027-01-04T10:30:00Z", "2027-01-04T21:00:00Z", title="Shift")
    travel_to(datetime(2027, 1, 4, 11, tzinfo=UTC))
    options, _ = options_for(client, session)
    assert list(options) == ["postpone"]


def test_a_session_under_way_can_be_moved(client):
    (session,) = plan_one(client)
    travel_to(parsed(session["start_time"]) + timedelta(minutes=50))
    options, proposal = options_for(client, session)
    (change,) = options["later_today"]["changes"]
    assert (change["type"], change["event_id"]) == ("moved", session["id"])
    assert approve(client, proposal).status_code == 200
    (event,) = calendar(client)
    assert event["status"] == "planned"


def test_without_a_free_place_other_work_may_move(client):
    (session,) = plan_one(client, deadline="2027-01-04T21:00:00Z", urgency=5)
    # The only other place today is taken by less important work.
    filler = add_task(client, title="Filler", estimated_minutes=120, urgency=1)
    placed = add_event(
        client, "2027-01-04T12:00:00Z", "2027-01-04T14:00:00Z", task_id=filler["id"]
    )
    client.patch(f"{API}/events/{placed['id']}", json={"pinned": False})
    add_event(client, "2027-01-04T14:00:00Z", "2027-01-04T21:00:00Z", title="Shift")
    # An hour before it: too short for the essay.
    travel_to(MONDAY + timedelta(hours=4))
    assert check_in(client, session, "missed").status_code == 200

    options, proposal = options_for(client, session)
    changes = {c["title"]: c for c in options["normal_hours"]["changes"]}
    assert {title: c["type"] for title, c in changes.items()} == {
        "Essay": "added",
        "Filler": "moved",
    }
    assert changes["Essay"]["after"]["end"] <= "2027-01-04T14:00:00Z"


def test_answers_that_make_no_sense_are_refused(client):
    (session,) = plan_one(client)
    lecture = add_event(client, title="Lecture")
    travel_to(parsed(session["start_time"]) - timedelta(minutes=1))
    assert check_in(client, session, "missed").status_code == 409
    assert check_in(client, session, "partial").status_code == 422
    assert check_in(client, session, "done", completed_minutes=5).status_code == 422
    assert check_in(client, lecture, "done").status_code == 409
    assert check_in(client, {"id": 999}, "done").status_code == 404
