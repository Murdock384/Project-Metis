from datetime import datetime, timedelta

from sqlalchemy import create_engine, inspect

from app.core.time import local_now
from app.db.upgrade import add_missing_columns

API = "/api/v1"


def test_utc_times_are_stored_as_local_time(client):
    created = client.post(
        f"{API}/events",
        json={
            "title": "Lecture",
            "start_time": "2027-01-04T09:00:00Z",
            "end_time": "2027-01-04T10:00:00Z",
        },
    )
    assert created.status_code == 201
    assert created.json()["start_time"] == "2027-01-04T10:00:00"


def test_summer_time_and_local_input(client):
    body = {"title": "A", "start_time": "2027-07-01T09:00:00Z", "end_time": "2027-07-01T10:00:00Z"}
    assert client.post(f"{API}/events", json=body).json()["start_time"] == "2027-07-01T11:00:00"
    body = {"title": "B", "start_time": "2027-07-01T09:00:00", "end_time": "2027-07-01T10:00:00"}
    assert client.post(f"{API}/events", json=body).json()["start_time"] == "2027-07-01T09:00:00"


def test_changing_only_the_end_time_with_an_offset(client):
    """Used to fail comparing an aware end with the stored naive start."""
    event = client.post(
        f"{API}/events",
        json={"title": "A", "start_time": "2027-01-04T10:00:00", "end_time": "2027-01-04T11:00:00"},
    ).json()
    updated = client.patch(
        f"{API}/events/{event['id']}", json={"end_time": "2027-01-04T11:30:00Z"}
    )
    assert updated.status_code == 200
    assert updated.json()["end_time"] == "2027-01-04T12:30:00"


def test_scheduler_uses_task_limits_and_the_current_time(client):
    earliest = (local_now() + timedelta(days=2)).replace(hour=15, minute=0, second=0, microsecond=0)
    client.post(
        f"{API}/tasks",
        json={"title": "Report", "estimated_minutes": 60, "earliest_start": earliest.isoformat()},
    )
    client.post(f"{API}/tasks", json={"title": "Email", "estimated_minutes": 15})
    result = client.post(f"{API}/tasks/schedule").json()
    starts = {e["task_title"]: datetime.fromisoformat(e["start_time"]) for e in result["events"]}
    assert starts["Report"] == earliest
    assert starts["Email"] >= local_now() - timedelta(minutes=1)


def test_old_databases_gain_the_new_columns(tmp_path):
    engine = create_engine(f"sqlite:///{(tmp_path / 'old.db').as_posix()}")
    with engine.begin() as connection:
        connection.exec_driver_sql("CREATE TABLE tasks (id INTEGER PRIMARY KEY, title TEXT)")
        connection.exec_driver_sql("INSERT INTO tasks (title) VALUES ('Keep me')")
    add_missing_columns(engine)
    add_missing_columns(engine)
    names = {column["name"] for column in inspect(engine).get_columns("tasks")}
    assert {"deadline", "earliest_start", "preferred_time"} <= names
    with engine.begin() as connection:
        assert connection.exec_driver_sql("SELECT title FROM tasks").scalar() == "Keep me"
    engine.dispose()
