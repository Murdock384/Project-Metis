from datetime import datetime, timedelta

from app.services.scheduler_service import (
    BusyBlock,
    SchedulableTask,
    SchedulerPreferences,
    schedule_pending_tasks,
)

MONDAY = datetime(2027, 1, 4)


def at(hour, minute=0, day=0):
    return MONDAY + timedelta(days=day, hours=hour, minutes=minute)


def task(id=1, minutes=60, **kwargs):
    return SchedulableTask(
        id=id, urgency=kwargs.pop("urgency", 3), difficulty=1, estimated_minutes=minutes, **kwargs
    )


def solve(tasks, busy=(), now=None, **prefs):
    blocks = [BusyBlock(start, end) for start, end in busy]
    results = schedule_pending_tasks(
        list(tasks), blocks, SchedulerPreferences(**prefs), anchor_date=MONDAY.date(), now=now
    )
    return {r.task_id: r for r in results}


def test_never_schedules_in_the_past():
    result = solve([task()], now=at(14, 7))[1]
    assert result.start_time == at(14, 15)


def test_moves_to_tomorrow_when_the_day_is_over():
    result = solve([task()], now=at(22, 30))[1]
    assert result.start_time == at(9, day=1)  # start of the default focus window


def test_finishes_by_the_deadline():
    busy = [(at(8), at(10))]
    result = solve([task(deadline=at(11))], busy)[1]
    assert (result.start_time, result.end_time) == (at(10), at(11))


def test_unscheduled_when_the_deadline_is_impossible():
    assert not solve([task(deadline=at(11))], [(at(8), at(10, 30))])[1].scheduled
    assert not solve([task(deadline=at(9))], now=at(12))[1].scheduled


def test_deadline_that_is_not_on_a_slot_boundary():
    result = solve([task(minutes=50, deadline=at(9, 10))], [(at(8), at(8, 15))])[1]
    assert result.scheduled and result.end_time <= at(9, 10)
    assert not solve([task(minutes=50, deadline=at(9, 4))], [(at(8), at(8, 15))])[1].scheduled


def test_deadline_before_working_hours_uses_the_day_before():
    result = solve([task(deadline=at(7, day=1))], now=at(20))[1]
    assert result.start_time == at(20)


def test_respects_earliest_start():
    assert solve([task(earliest_start=at(15, 20))])[1].start_time == at(15, 30)
    assert not solve([task(earliest_start=at(9, day=30))])[1].scheduled


def test_preferred_time_is_used_when_free():
    assert solve([task(preferred_time="evening")])[1].start_time == at(17)
    assert solve([task(preferred_time="afternoon", urgency=5)])[1].start_time == at(12)


def test_preferred_time_waits_for_tomorrow_but_never_drops_the_task():
    assert solve([task(preferred_time="morning")], now=at(13))[1].start_time == at(9, day=1)
    tight = solve([task(preferred_time="evening", deadline=at(12))])[1]
    assert tight.scheduled and tight.end_time <= at(12)


def test_event_crossing_working_hours_still_blocks_time():
    busy = [(at(7), at(9)), (at(21), at(23))]
    assert solve([task()], busy)[1].start_time == at(9)
    late = solve([task(earliest_start=at(20, 30))], busy)[1]
    assert late.start_time == at(9, day=1)


def test_overlapping_events_do_not_break_the_schedule():
    busy = [(at(8), at(10)), (at(9), at(11))]
    assert solve([task()], busy)[1].start_time == at(11)


def test_tasks_do_not_overlap_each_other():
    results = solve([task(id=i, minutes=90) for i in range(1, 6)], [(at(10), at(12))])
    spans = sorted((r.start_time, r.end_time) for r in results.values())
    assert len(spans) == 5
    assert all(first[1] <= second[0] for first, second in zip(spans, spans[1:]))


def test_break_and_daily_cap_still_apply():
    results = solve(
        [task(id=1), task(id=2), task(id=3)], min_break_minutes=30, max_daily_task_minutes=120
    )
    starts = sorted(r.start_time for r in results.values())
    assert starts[1] - starts[0] >= timedelta(minutes=90)
    assert starts[2].date() > starts[0].date()
