"""Loads the scenario files and checks what they say must be true."""

import tomllib
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from app.core.scheduling.plan_diff import PlanDiff
from app.core.scheduling.progress import ASSUME_MISSED_AFTER
from app.core.scheduling.rescheduler import Rescheduler
from app.core.scheduling.types import (
    CurrentSession,
    FixedBlock,
    OptionKind,
    Plan,
    PlanOption,
    PlanPreferences,
    PlanRequest,
    PlanTask,
)
from app.schemas.scenario import ScenarioExpectations, ScenarioFile

SCENARIO_DIR = Path(__file__).parent / "scenarios"


@dataclass(frozen=True)
class Scenario:
    name: str
    description: str
    needs: str
    request: PlanRequest
    # Planned sessions whose work is part of the request, because they must move.
    released: tuple[CurrentSession, ...]
    expect: ScenarioExpectations
    options: dict[OptionKind, ScenarioExpectations]


def load_scenarios() -> list[Scenario]:
    return [_load(path) for path in sorted(SCENARIO_DIR.glob("*.toml"))]


def read_scenario(name: str) -> ScenarioFile:
    """The file as written. Raises FileNotFoundError if there is none."""
    path = next((p for p in SCENARIO_DIR.glob("*.toml") if p.stem == name), None)
    if path is None:
        raise FileNotFoundError(name)
    return ScenarioFile.model_validate(tomllib.loads(path.read_text(encoding="utf-8")))


def _load(path: Path) -> Scenario:
    data = read_scenario(path.stem)
    preferences = PlanPreferences(**data.preferences.model_dump(exclude_unset=True))

    def local(value: datetime | None) -> datetime | None:
        return value.replace(tzinfo=preferences.tz) if value else None

    tasks = tuple(
        PlanTask(
            id=number,
            remaining_minutes=task.minutes,
            deadline=local(task.deadline),
            earliest_start=local(task.earliest_start),
            **task.model_dump(exclude={"minutes", "deadline", "earliest_start"}),
        )
        for number, task in enumerate(data.tasks, start=1)
    )
    fixed = tuple(
        FixedBlock(
            title=block.title,
            start=local(block.start),
            end=local(block.end),
            counts_toward_limit=block.counts_toward_limit,
            is_exam=block.is_exam,
        )
        for block in data.calendar
    )
    ids = {task.title: task.id for task in tasks}
    now = local(data.now)
    current = [
        CurrentSession(
            event_id=number, task_id=ids[s.task], start=local(s.start), end=local(s.end)
        )
        for number, s in enumerate(data.current, start=1)
        if now < local(s.end) + ASSUME_MISSED_AFTER
    ]
    covered = defaultdict(int)
    for session in current:
        covered[session.task_id] += session.minutes
    waiting = tuple(
        task.model_copy(update={"remaining_minutes": task.remaining_minutes - covered[task.id]})
        for task in tasks
    )
    request = PlanRequest(now=now, tasks=waiting, fixed=fixed, preferences=preferences)
    replan = Rescheduler.release(request, current)
    return Scenario(
        name=path.stem,
        description=data.description,
        needs=data.needs,
        request=replan.request,
        released=replan.released,
        expect=data.expect,
        options=data.options,
    )


def unmet_options(scenario: Scenario, options: tuple[PlanOption, ...]) -> list[str]:
    if not scenario.options:
        return []
    offered = [option.kind for option in options]
    if offered != list(scenario.options):
        wanted = ", ".join(scenario.options)
        return [f"should offer {wanted}, but offers {', '.join(offered)}"]
    failures = []
    for option in options:
        expect = scenario.options[option.kind]
        messages = unmet_expectations(scenario, option.plan, expect)
        if expect.longer_days:
            for field, wanted in expect.longer_days.model_dump(exclude_none=True).items():
                found = getattr(option.longer_days, field, None)
                if found != wanted:
                    messages.append(f"longer days have {field} {found}, not {wanted}")
        failures += [f"{option.kind}: {message}" for message in messages]
    return failures


def unmet_expectations(
    scenario: Scenario, plan: Plan, expect: ScenarioExpectations | None = None
) -> list[str]:
    expect = expect or scenario.expect
    tz = scenario.request.preferences.tz
    titles = {task.id: task.title for task in scenario.request.tasks}

    sessions = defaultdict(list)
    per_day = defaultdict(int)
    for session in plan.sessions:
        start = session.start.astimezone(tz).replace(tzinfo=None)
        end = session.end.astimezone(tz).replace(tzinfo=None)
        sessions[titles[session.task_id]].append((start, end))
        per_day[start.date()] += session.minutes
    missing = defaultdict(int)
    reasons = {}
    for entry in plan.unscheduled:
        missing[titles[entry.task_id]] += entry.minutes
        reasons[titles[entry.task_id]] = entry.reason.value

    failures = [f"'{t}' does not fully fit" for t in expect.fully_scheduled if missing[t]]
    for title, reason in expect.not_scheduled.items():
        if sessions[title]:
            failures.append(f"'{title}' should not be scheduled")
        elif reasons.get(title) != reason:
            failures.append(f"'{title}' should report {reason}, got {reasons.get(title)}")
    for title, minutes in expect.short_by.items():
        if missing[title] != minutes:
            failures.append(f"'{title}' is short {missing[title]} min, not {minutes}")
    for title, count in expect.session_count.items():
        if len(sessions[title]) != count:
            failures.append(f"'{title}' has {len(sessions[title])} sessions, not {count}")
    for title, moment in expect.starts_at.items():
        found = [start for start, _ in sessions[title][:1]]
        if found != [moment]:
            failures.append(f"'{title}' starts {found}, not {moment}")
    for title, (first_hour, last_hour) in expect.starts_between.items():
        hours = [start.hour for start, _ in sessions[title]]
        if not hours or not all(first_hour <= hour < last_hour for hour in hours):
            failures.append(f"'{title}' should start between {first_hour}:00 and {last_hour}:00")
    for title, minutes in expect.shortest_session.items():
        lengths = [(end - start).total_seconds() / 60 for start, end in sessions[title]]
        if any(length < minutes for length in lengths):
            failures.append(f"'{title}' has a {min(lengths):.0f} min session, under {minutes}")
    for title, latest in expect.ends_by.items():
        if not sessions[title] or max(end for _, end in sessions[title]) > latest:
            failures.append(f"'{title}' should be finished by {latest}")
    for title, (earliest, latest) in expect.never_between.items():
        if any(start < latest and end > earliest for start, end in sessions[title]):
            failures.append(f"'{title}' should not be between {earliest} and {latest}")
    if expect.moved is not None:
        changes = PlanDiff.build(scenario.released, plan)
        moved = sorted(titles[c.task_id] for c in changes if c.before)
        if moved != sorted(expect.moved):
            failures.append(f"moves {moved}, not {expect.moved}")
    for day, most in expect.max_minutes_on.items():
        if per_day[day] > most:
            failures.append(f"{day} has {per_day[day]} min of work, more than {most}")
    limit = expect.max_minutes_per_day
    if limit is not None:
        failures += [f"{day} has {m} min of work" for day, m in per_day.items() if m > limit]
    return failures
