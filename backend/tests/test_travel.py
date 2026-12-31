"""Trips around sessions: reserved first, exact after approval."""

from datetime import timedelta
from uuid import uuid4

import pytest

from app.api.providers import get_route_providers
from app.main import app
from app.schemas.transport_models import RoutePlan
from app.services.routing.base import RouteProviderError
from tests.test_api import API, add_event, add_task, parsed
from tests.test_proposals import approve, calendar, preview
from tests.test_rescheduling import at_monday_morning  # noqa: F401

HOME = {"label": "Home", "address": "Rynek 1, Wroclaw"}
GYM = {"label": "Gym", "address": "Legnicka 58, Wroclaw"}


class FakeGoogle:
    """Every ride takes the same time."""

    def __init__(self):
        self.minutes = 20
        self.fails = False
        self.requests = []

    async def calculate_route(self, request):
        self.requests.append(request)
        if self.fails:
            raise RouteProviderError("no answer")
        ride = timedelta(minutes=self.minutes)
        leave = request.departure_time or request.routing_arrival_time - ride
        return [
            RoutePlan(
                plan_id=uuid4(),
                revision=request.revision,
                provider="google",
                generated_at=leave,
                route_departure_time=leave,
                safe_leave_time=leave - timedelta(minutes=request.safety_buffer_minutes),
                estimated_arrival_time=leave + ride,
                requested_arrival_time=request.requested_arrival_time,
                duration_minutes=self.minutes,
                summary="Take 33",
                steps=[],
            )
        ]


@pytest.fixture
def google(client):
    fake = FakeGoogle()
    app.dependency_overrides[get_route_providers] = lambda: {"google": fake}
    client.patch(f"{API}/preferences", json={"home_location": HOME})
    yield fake
    app.dependency_overrides.clear()


def split(client):
    events = calendar(client)
    trips = [e for e in events if e["event_type"] == "transport"]
    return next(e for e in events if e["task_id"]), trips


def test_trips_are_proposed_then_exact(client, google):
    add_task(client, title="Gym", estimated_minutes=60, location=GYM)
    (change,) = preview(client)["options"][0]["changes"]
    # A 20 minute ride plus 10 to leave safely and 5 at the gym.
    assert client.get(f"{API}/tasks").json()[0]["travel_minutes"] == 35
    there, back = change["trips"]
    assert there["end"] == change["after"]["start"] and back["start"] == change["after"]["end"]
    assert parsed(there["end"]) - parsed(there["start"]) == timedelta(minutes=35)
    assert there["source"] == "google"
    # One request for the estimate, none for possible times.
    assert len(google.requests) == 1

    assert approve(client, preview(client)).status_code == 200
    gym, (out, home) = split(client)
    assert out["title"] == "Travel to Gym"
    assert gym["trip"] is None
    assert out["trip"] == {"session_id": gym["id"], "direction": "there", "status": "planned"}
    assert home["trip"]["direction"] == "back"
    assert parsed(gym["start_time"]) - parsed(out["start_time"]) == timedelta(minutes=35)
    assert home["start_time"] == gym["end_time"]
    # The real ride home needs no margins.
    assert parsed(home["end_time"]) - parsed(home["start_time"]) == timedelta(minutes=20)
    trip = client.get(f"{API}/transport-events/{home['id']}").json()
    assert (trip["status"], trip["route_plan"]["summary"]) == ("planned", "Take 33")


def test_planning_works_without_an_answer_from_google(client, google):
    google.fails = True
    add_task(client, title="Gym", estimated_minutes=60, location=GYM)
    proposal = preview(client)
    trips = proposal["options"][0]["changes"][0]["trips"]
    assert {trip["source"] for trip in trips} == {"assumed"}
    assert approve(client, proposal).status_code == 200
    _, (out, _) = split(client)
    assert client.get(f"{API}/transport-events/{out['id']}").json()["status"] == "estimated"


def test_a_moved_session_takes_its_trips_along(client, google):
    add_task(client, title="Gym", estimated_minutes=60, location=GYM)
    approve(client, preview(client))
    gym, (out, _) = split(client)
    # An appointment during the trip there is reason enough to move.
    add_event(client, out["start_time"], gym["start_time"], title="Call")
    proposal = preview(client)
    (change,) = proposal["options"][0]["changes"]
    assert (change["type"], change["event_id"]) == ("moved", gym["id"])
    assert approve(client, proposal).status_code == 200
    moved, (out, home) = split(client)
    assert moved["start_time"] == change["after"]["start"]
    assert parsed(out["end_time"]) <= parsed(moved["start_time"])
    assert home["start_time"] == moved["end_time"]


def test_a_ride_longer_than_reserved_is_reported(client, google):
    add_task(client, title="Gym", estimated_minutes=60, location=GYM, travel_minutes=15)
    proposal = preview(client)
    after = proposal["options"][0]["changes"][0]["after"]
    end = parsed(after["end"]) + timedelta(minutes=15)
    add_event(client, end.isoformat(), (end + timedelta(hours=1)).isoformat(), title="Call")
    proposal = preview(client)
    google.minutes = 200
    assert approve(client, proposal).status_code == 200
    _, trips = split(client)
    statuses = {
        client.get(f"{API}/transport-events/{t['id']}").json()["status"] for t in trips
    }
    assert "too_tight" in statuses
    # The reserved time stays on the calendar.
    lengths = [parsed(t["end_time"]) - parsed(t["start_time"]) for t in trips]
    assert timedelta(minutes=15) in lengths


def test_moving_or_deleting_by_hand_keeps_trips_in_step(client, google):
    task = add_task(client, title="Gym", estimated_minutes=60, location=GYM)
    approve(client, preview(client))
    gym, _ = split(client)
    times = {"start_time": "2027-01-06T15:00:00Z", "end_time": "2027-01-06T16:00:00Z"}
    client.patch(f"{API}/events/{gym['id']}", json=times)
    _, (out, home) = split(client)
    assert (out["end_time"], home["start_time"]) == (times["start_time"], times["end_time"])
    assert client.delete(f"{API}/tasks/{task['id']}").status_code == 204
    assert calendar(client) == []


def test_old_estimates_are_forgotten_when_a_place_changes(client, google):
    task = add_task(client, title="Gym", location=GYM)
    own = add_task(client, title="Shop", location=GYM, travel_minutes=10)
    preview(client)
    client.patch(f"{API}/preferences", json={"home_location": GYM})
    tasks = {t["id"]: t for t in client.get(f"{API}/tasks").json()}
    assert tasks[task["id"]]["travel_minutes"] is None
    assert tasks[own["id"]]["travel_minutes"] == 10


def appointment(client, **values):
    return add_event(
        client,
        "2027-01-05T18:30:00+01:00",
        "2027-01-05T19:00:00+01:00",
        title="Meet Mevin",
        **values,
    )


def trips_around(client, event):
    trips = [e for e in calendar(client) if (e["trip"] or {}).get("session_id") == event["id"]]
    return {trip["trip"]["direction"]: trip for trip in trips}


def test_an_appointment_with_a_place_gets_real_trips(client, google):
    meeting = appointment(client, location=GYM)
    trips = trips_around(client, meeting)
    # A 20 minute ride, 5 to spare on arrival and 10 to leave safely.
    leave = parsed(meeting["start_time"]) - timedelta(minutes=35)
    assert parsed(trips["there"]["start_time"]) == leave
    assert trips["back"]["start_time"] == meeting["end_time"]
    assert {trip["trip"]["status"] for trip in trips.values()} == {"planned"}

    moved = {"start_time": "2027-01-05T19:00:00Z", "end_time": "2027-01-05T19:30:00Z"}
    client.patch(f"{API}/events/{meeting['id']}", json=moved)
    trips = trips_around(client, meeting)
    assert parsed(trips["there"]["start_time"]) == parsed(moved["start_time"]) - timedelta(
        minutes=35
    )
    assert trips["there"]["trip"]["status"] == "planned"

    assert client.delete(f"{API}/events/{meeting['id']}").status_code == 204
    assert calendar(client) == []


def test_work_keeps_clear_of_the_trips_of_an_appointment(client, google):
    meeting = appointment(client, location=GYM)
    trips = trips_around(client, meeting)
    add_task(
        client, title="Read", estimated_minutes=60, earliest_start="2027-01-05T17:00:00+01:00"
    )
    (change,) = preview(client)["options"][0]["changes"]
    after = change["after"]
    assert parsed(after["end"]) <= parsed(trips["there"]["start_time"]) or parsed(
        after["start"]
    ) >= parsed(trips["back"]["end_time"])


def test_an_appointment_is_saved_without_an_answer_from_google(client, google):
    google.fails = True
    trips = trips_around(client, appointment(client, location=GYM))
    assert {trip["trip"]["status"] for trip in trips.values()} == {"estimated"}


def test_an_appointment_without_a_home_address_has_no_trips(client, google):
    client.patch(f"{API}/preferences", json={"home_location": None})
    assert trips_around(client, appointment(client, location=GYM)) == {}
