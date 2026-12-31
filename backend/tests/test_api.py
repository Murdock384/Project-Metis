from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import pytest

from app.db.base import SessionLocal
from app.db.types import UTCDateTime
from app.models import ScheduledEvent, Task

API = "/api/v1"


def parsed(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def add_task(client, **values):
    response = client.post(f"{API}/tasks", json={"title": "Essay", **values})
    assert response.status_code == 201, response.text
    return response.json()


def add_event(client, start="2027-01-05T10:00:00+01:00", end="2027-01-05T11:00:00+01:00", **values):
    payload = {"start_time": start, "end_time": end, **values}
    response = client.post(f"{API}/events", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def test_times_survive_saving_and_reloading(client):
    created = add_event(client, title="Lecture")
    (reloaded,) = client.get(f"{API}/events").json()
    assert reloaded["start_time"] == created["start_time"] == "2027-01-05T09:00:00Z"

    task = add_task(client, deadline="2027-01-08T18:00:00+01:00")
    assert task["deadline"] == "2027-01-08T17:00:00Z"
    assert client.get(f"{API}/tasks").json()[0]["deadline"] == "2027-01-08T17:00:00Z"


def test_times_without_a_timezone_are_refused(client):
    response = client.post(
        f"{API}/events",
        json={"title": "x", "start_time": "2027-01-05T10:00:00", "end_time": "2027-01-05T11:00:00"},
    )
    assert response.status_code == 422
    with pytest.raises(ValueError, match="timezone"):
        UTCDateTime().process_bind_param(datetime(2027, 1, 5), None)


def test_a_commitment_does_not_create_a_task(client):
    event = add_event(client, title="Lecture", category="university")
    assert (event["event_type"], event["task_id"]) == ("commitment", None)
    assert (event["pinned"], event["category"]) == (True, "university")
    assert client.get(f"{API}/tasks").json() == []


def test_new_task_fields_are_saved(client):
    task = add_task(
        client,
        estimated_minutes=300,
        splittable=True,
        min_session_minutes=45,
        max_session_minutes=90,
        location={"address": "Main Library"},
    )
    assert task["remaining_minutes"] == 300
    assert task["location"]["address"] == "Main Library"
    cleared = client.patch(f"{API}/tasks/{task['id']}", json={"location": None}).json()
    assert cleared["location"] is None


@pytest.mark.parametrize(
    "change",
    [
        {"min_session_minutes": 200},
        {"earliest_start": "2027-01-09T08:00:00Z"},
        {"title": None},
        {"status": "nonsense"},
    ],
)
def test_task_updates_that_make_no_sense_are_refused(client, change):
    task = add_task(client, deadline="2027-01-08T18:00:00Z")
    assert client.patch(f"{API}/tasks/{task['id']}", json=change).status_code == 422


def test_remaining_work_follows_completed_sessions(client):
    task = add_task(client, estimated_minutes=90)
    event = add_event(client, task_id=task["id"])
    with SessionLocal() as db:
        db.get(ScheduledEvent, event["id"]).completed_minutes = 30
        db.commit()
        assert db.get(Task, task["id"]).remaining_minutes == 60


def test_moving_an_event_pins_it_and_it_can_be_unpinned(client):
    event = add_event(client, title="Gym")
    url = f"{API}/events/{event['id']}"
    assert client.patch(url, json={"pinned": False}).json()["pinned"] is False
    assert client.patch(url, json={"end_time": "2027-01-05T12:00:00Z"}).json()["pinned"] is True


def test_deleting_one_of_two_sessions_keeps_the_task_scheduled(client):
    task = add_task(client)
    first = add_event(client, task_id=task["id"])
    second = add_event(client, "2027-01-06T10:00:00Z", "2027-01-06T11:00:00Z", task_id=task["id"])
    client.delete(f"{API}/events/{first['id']}")
    assert client.get(f"{API}/tasks").json()[0]["status"] == "scheduled"
    client.delete(f"{API}/events/{second['id']}")
    assert client.get(f"{API}/tasks").json()[0]["status"] == "pending"


def test_home_location_and_decision_mode(client):
    assert client.get(f"{API}/preferences").json()["decision_mode"] == "recommend"
    updated = client.patch(
        f"{API}/preferences",
        json={"home_location": {"address": "Home Street 1"}, "decision_mode": "choose"},
    ).json()
    assert updated["home_location"]["address"] == "Home Street 1"
    assert updated["decision_mode"] == "choose"


def test_schedule_endpoint_uses_the_users_timezone(client, monkeypatch):
    # A commitment 08:00-21:00 local time today leaves only the last hour.
    morning = datetime(2027, 1, 4, 6, tzinfo=UTC)
    monkeypatch.setattr("app.api.v1.endpoints.tasks.utcnow", lambda: morning)
    preferences = client.get(f"{API}/preferences").json()
    assert preferences["timezone"] == "Europe/Warsaw"

    today = morning.astimezone(ZoneInfo("Europe/Warsaw"))
    block_start = today.replace(hour=8, minute=0, second=0, microsecond=0)
    client.patch(f"{API}/preferences", json={
        "max_daily_task_minutes": 840,
        # Otherwise tomorrow's focus hours would rightly win over tonight.
        "peak_focus_start_hour": 21,
        "peak_focus_end_hour": 22,
    })
    add_event(
        client,
        block_start.isoformat(),
        block_start.replace(hour=21).isoformat(),
        title="All day event",
    )
    add_task(client, estimated_minutes=60, deadline=block_start.replace(hour=22).isoformat())
    result = client.post(f"{API}/tasks/schedule").json()
    start = parsed(result["events"][0]["start_time"])
    assert start == block_start.replace(hour=21).astimezone(UTC)
