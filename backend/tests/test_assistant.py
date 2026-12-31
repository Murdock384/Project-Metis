import base64
import json
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from app.api.v1.endpoints import assistant as endpoint
from app.core.config import settings
from app.services import gemini_service

API = "/api/v1/assistant"
TZ = ZoneInfo("Europe/Warsaw")
NOW = datetime(2027, 1, 4, 7, 0, tzinfo=TZ)  # a Monday, before working hours


def at(hour, minute=0, day=0):
    return (NOW.replace(hour=0) + timedelta(days=day, hours=hour, minutes=minute)).isoformat()


def local(hour, minute=0, day=0):
    """What Gemini answers: no offset."""
    return at(hour, minute, day)[:16]


def same(first, second):
    return datetime.fromisoformat(first) == datetime.fromisoformat(second)


def model_task(**overrides):
    return {
        "id": None,
        "title": "Read chapter",
        "estimated_minutes": 60,
        "urgency": 3,
        "difficulty": 3,
        "category": "Study",
        "fixed_start": None,
        "earliest_start": None,
        "deadline": None,
        "preferred_time": "any",
        "guessed": [],
        **overrides,
    }


def draft(id="a", **overrides):
    return {"id": id, "title": f"Task {id}", "estimated_minutes": 60, **overrides}


class FakeGemini:
    """Stands in for the SDK client and records what it was asked."""

    def __init__(self):
        self.answer = {}
        self.error = None
        self.busy = 0
        self.calls = []

    def __call__(self, api_key, http_options):
        assert http_options.retry_options.attempts == 1
        self.interactions = self
        return self

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if self.busy:
            self.busy -= 1
            raise ApiError("overloaded", 503)
        if self.error is not None:
            raise self.error
        text = self.answer if isinstance(self.answer, str) else json.dumps(self.answer)
        return type("Interaction", (), {"output_text": text})()

    def says(self, *tasks, transcript=None, reply="Got it.", question=None):
        self.answer = {
            "transcript": transcript,
            "reply": reply,
            "question": question,
            "tasks": list(tasks),
        }


@pytest.fixture
def gemini(monkeypatch):
    fake = FakeGemini()
    monkeypatch.setattr(gemini_service.genai, "Client", fake)
    return fake


@pytest.fixture(autouse=True)
def frozen_clock(monkeypatch):
    monkeypatch.setattr(endpoint, "utcnow", lambda: NOW.astimezone(UTC))


def plan(client, message="", audio=None, **extra):
    files = {"audio": audio} if audio else None
    return client.post(
        f"{API}/plan", data={"payload": json.dumps({"message": message, **extra})}, files=files
    )


def add_event(client, start, end, title="Lecture"):
    response = client.post(
        "/api/v1/events", json={"title": title, "start_time": start, "end_time": end}
    )
    assert response.status_code == 201


def saved(client):
    return client.get("/api/v1/events").json(), client.get("/api/v1/tasks").json()


def test_plan_places_drafts_without_saving(client, gemini):
    gemini.says(
        model_task(title="Dentist", fixed_start=local(15), guessed=["difficulty", "nonsense"]),
        model_task(title="Essay", deadline=local(23, 59), preferred_time="afternoon"),
        question="How long is the essay?",
    )
    response = plan(client, "dentist at 3 and finish the essay today")
    assert response.status_code == 200
    body = response.json()
    dentist, essay = body["drafts"]
    assert same(dentist["start_time"], at(15))
    assert dentist["status"] == "placed"
    assert dentist["guessed"] == ["difficulty"]
    assert same(essay["start_time"], at(12))
    assert body["question"] == "How long is the essay?"
    assert body["transcript"] is None
    assert saved(client) == ([], [])


def test_request_sent_to_gemini(client, gemini):
    gemini.says(model_task())
    history = [{"role": "user", "text": f"turn {i}"} for i in range(12)]
    add_event(client, at(9), at(10), title="Private appointment")
    plan(client, "read", history=history, drafts=[draft("keep", deadline="2027-01-04T19:00:00Z")])

    call = gemini.calls[0]
    assert call["store"] is False
    assert call["model"] == settings.gemini_model
    assert call["response_format"]["schema"]["required"]
    context = json.loads(call["input"][0]["text"])
    assert context["now"] == "2027-01-04T07:00"
    assert context["upcoming_dates"][1] == "Tuesday 2027-01-05"
    assert [turn["text"] for turn in context["conversation"]][0] == "turn 2"
    assert context["current_drafts"][0]["id"] == "keep"
    # Gemini works in local time.
    assert context["current_drafts"][0]["deadline"] == "2027-01-04T20:00"
    assert "Private appointment" not in json.dumps(call["input"])


def test_voice_message(client, gemini):
    gemini.says(model_task(), transcript="Read a chapter tomorrow")
    response = plan(client, audio=("voice.webm", b"sound", "audio/webm;codecs=opus"))
    assert response.status_code == 200
    assert response.json()["transcript"] == "Read a chapter tomorrow"
    sent = gemini.calls[0]["input"][1]
    assert sent["mime_type"] == "audio/webm"
    assert base64.b64decode(sent["data"]) == b"sound"


@pytest.mark.parametrize("declared", ["audio/mp4", "audio/x-m4a", "audio/m4a"])
def test_phone_recordings_are_sent_as_m4a(client, gemini, declared):
    gemini.says(model_task(), transcript="Read")
    assert plan(client, audio=("voice.m4a", b"sound", declared)).status_code == 200
    assert gemini.calls[0]["input"][1]["mime_type"] == "audio/m4a"


def test_unusable_recordings(client, gemini, monkeypatch):
    assert plan(client, audio=("a.webm", b"", "audio/webm")).status_code == 422
    assert plan(client, audio=("a.txt", b"hello", "text/plain")).status_code == 422
    monkeypatch.setattr(endpoint, "MAX_AUDIO_BYTES", 3)
    assert plan(client, audio=("a.webm", b"sound", "audio/webm")).status_code == 413
    monkeypatch.undo()
    assert gemini.calls == []


def test_silent_recording(client, gemini):
    gemini.says(model_task(), transcript="")
    response = plan(client, audio=("a.webm", b"noise", "audio/webm"))
    assert response.status_code == 422
    assert "couldn't hear" in response.json()["detail"]


def test_rejects_empty_and_invalid_requests(client, gemini):
    assert plan(client, "   ").status_code == 422
    assert plan(client, "x" * 4001).status_code == 422
    assert client.post(f"{API}/plan", data={"payload": "not json"}).status_code == 422
    assert gemini.calls == []


def test_ids_are_kept_and_never_duplicated(client, gemini):
    gemini.says(model_task(id="keep"), model_task(id="keep"), model_task(id="invented"))
    ids = [d["id"] for d in plan(client, "change", drafts=[draft("keep")]).json()["drafts"]]
    assert ids[0] == "keep"
    assert len(set(ids)) == 3 and "invented" not in ids


def test_out_of_range_values_are_clamped(client, gemini):
    gemini.says(
        model_task(estimated_minutes=0, urgency=9, difficulty=-1, category="Naps"),
        model_task(deadline="2027-01-05"),
    )
    first, second = plan(client, "things").json()["drafts"]
    assert (first["estimated_minutes"], first["urgency"], first["difficulty"]) == (5, 5, 1)
    assert first["category"] == "Other"
    assert same(second["deadline"], at(23, 59, day=1))


@pytest.mark.parametrize(
    "answer", ["not json", "[]", "{}", {"reply": "x", "tasks": [model_task(deadline="Friday")]}]
)
def test_unreadable_answers(client, gemini, answer):
    gemini.answer = answer
    assert plan(client, "things").status_code == 502


class ApiError(Exception):
    def __init__(self, message, status_code=None):
        super().__init__(message)
        self.status_code = status_code


class APITimeoutError(Exception):
    pass


@pytest.mark.parametrize(
    "error, status",
    [
        (ApiError("API key not valid", 400), 503),
        (ApiError("forbidden", 403), 503),
        (ApiError("no such model", 404), 503),
        (ApiError("quota", 429), 429),
        (ApiError("server", 500), 502),
        (APITimeoutError("slow"), 504),
        (ConnectionError("offline"), 502),
    ],
)
def test_gemini_failures(client, gemini, error, status):
    gemini.error = error
    assert plan(client, "things").status_code == status


@pytest.mark.parametrize("busy, status, calls", [(2, 200, 3), (3, 503, 3)])
def test_overload_is_retried_briefly(client, gemini, monkeypatch, busy, status, calls):
    waits = []
    monkeypatch.setattr(gemini_service.clock, "sleep", waits.append)
    gemini.says(model_task())
    gemini.busy = busy
    response = plan(client, "things")
    assert response.status_code == status
    assert len(gemini.calls) == calls
    assert waits == [1.0, 2.0]
    if status == 503:
        assert "busy" in response.json()["detail"]


def test_out_of_credit_points_to_billing(client, gemini):
    gemini.error = ApiError("Your prepayment credits are depleted.", 402)
    response = plan(client, "things")
    assert response.status_code == 503
    assert "billing" in response.json()["detail"]


def test_missing_key(client, gemini, monkeypatch):
    monkeypatch.setattr(settings, "gemini_api_key", "")
    response = plan(client, "things")
    assert response.status_code == 503
    assert "GEMINI_API_KEY" in response.json()["detail"]


def preview(client, *drafts):
    response = client.post(f"{API}/preview", json={"drafts": list(drafts)})
    assert response.status_code == 200
    return response.json()["drafts"]


def test_preview_explains_conflicts(client, gemini):
    add_event(client, at(9), at(10))
    overlap, past, twin, late = preview(
        client,
        draft("a", fixed_start=at(9, 30)),
        draft("b", fixed_start=at(6)),
        draft("c", fixed_start=at(10)),
        draft("d", fixed_start=at(14), deadline=at(14, 30)),
    )
    assert overlap["status"] == "conflict" and "Lecture (09:00-10:00)" in overlap["note"]
    assert past["status"] == "conflict" and "passed" in past["note"]
    assert twin["status"] == "conflict" and "Task a" in twin["note"]
    assert late["status"] == "conflict" and "deadline" in late["note"]
    assert gemini.calls == []


def test_preview_explains_unplaced_drafts(client):
    long, late, far = preview(
        client,
        draft("a", estimated_minutes=1000),
        draft("b", deadline=at(7, 30)),
        draft("c", earliest_start=at(9, day=20)),
    )
    assert [d["status"] for d in (long, late, far)] == ["unplaced"] * 3
    assert "splitting" in long["note"]
    assert "deadline" in late["note"]
    assert "plans ahead" in far["note"]


def test_flexible_drafts_avoid_events_and_fixed_drafts(client):
    add_event(client, at(8), at(11))
    fixed, flexible = preview(
        client, draft("a", fixed_start=at(11)), draft("b", deadline=at(13))
    )
    assert fixed["status"] == "placed"
    assert same(flexible["start_time"], at(12))


def confirm(client, *drafts):
    return client.post(f"{API}/confirm", json={"drafts": list(drafts)})


def test_confirm_saves_everything(client):
    drafts = [
        draft("a", fixed_start=at(15)),
        draft("b", deadline=at(20), preferred_time="morning", category="Study"),
        draft("c", estimated_minutes=1000),
    ]
    shown = preview(client, *drafts)
    response = confirm(client, *shown)
    assert response.status_code == 201
    body = response.json()
    assert {e["title"]: (e["event_type"], e["source"], e["pinned"]) for e in body["events"]} == {
        "Task a": ("commitment", "manual", True),
        "Task b": ("task", "scheduler", False),
    }
    assert [t["title"] for t in body["pending_tasks"]] == ["Task c"]

    events, tasks = saved(client)
    assert same(events[0]["start_time"], shown[1]["start_time"])
    assert same(events[1]["start_time"], at(15))
    # An exact time is a commitment, so it has no task.
    assert {t["title"]: t["status"] for t in tasks} == {"Task b": "scheduled", "Task c": "pending"}
    stored = next(t for t in tasks if t["title"] == "Task b")
    assert same(stored["deadline"], at(20))
    assert stored["preferred_time"] == "morning"


def test_drafts_keep_clear_of_planned_sessions(client):
    first = preview(client, draft("a"))
    assert confirm(client, *first).status_code == 201
    second = preview(client, draft("b"))[0]
    assert second["status"] == "placed"
    assert second["start_time"] >= first[0]["end_time"]


def test_limits_that_cannot_both_hold(client):
    (shown,) = preview(client, draft("a", earliest_start=at(15), deadline=at(12)))
    assert shown["status"] == "conflict"
    assert confirm(client, shown).status_code == 409


def test_drafts_without_a_timezone_are_refused(client):
    body = {"drafts": [draft("a", fixed_start=local(15))]}
    assert client.post(f"{API}/preview", json=body).status_code == 422


@pytest.mark.parametrize(
    "bad",
    [
        draft("b", start_time=at(9, 30)),
        draft("b", start_time=at(6)),
        draft("b", start_time=at(12, 30)),
        draft("b", start_time=at(14), deadline=at(14, 30)),
        draft("b", start_time=at(14), earliest_start=at(15)),
    ],
    ids=["event", "past", "other-draft", "deadline", "too-early"],
)
def test_confirm_is_all_or_nothing(client, bad):
    add_event(client, at(9), at(10))
    before = saved(client)
    response = confirm(client, draft("a", start_time=at(12)), bad)
    assert response.status_code == 409
    assert "Task b" in response.json()["detail"]
    assert saved(client) == before


def test_confirm_needs_a_draft(client):
    assert confirm(client).status_code == 422
