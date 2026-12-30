"""Shows whether the scheduler can be trusted: uv run python -m evaluation.check

Prints every scenario as a day view, then a scorecard and a random stress
check. Exits with an error if anything that should work today doesn't.
"""

import argparse
import random
import sys
from collections import defaultdict
from collections.abc import Callable
from datetime import datetime, timedelta

from app.core.scheduling.baseline import BaselineScheduler
from app.core.scheduling.plan_options import PlanOptions
from app.core.scheduling.plan_score import PlanScorer
from app.core.scheduling.types import (
    FixedBlock,
    LongerDays,
    OptionKind,
    Plan,
    PlanOption,
    PlanPreferences,
    PlanRequest,
    PlanTask,
)
from app.core.scheduling.validator import PlanValidator, Violation
from evaluation.scenarios import load_scenarios, unmet_expectations, unmet_options



def baseline_options(request: PlanRequest) -> tuple[PlanOption, ...]:
    return (PlanOption(OptionKind.NORMAL_HOURS, BaselineScheduler.plan(request)),)


SCHEDULERS: dict[str, Callable[[PlanRequest], tuple[PlanOption, ...]]] = {
    "baseline": baseline_options,
    "metis": PlanOptions.build,
}
# Random cases only check the hard rules, so Metis gets less time on fewer.
RANDOM_SCHEDULERS = {
    "baseline": (baseline_options, 300),
    "metis": (lambda request: PlanOptions.build(request, seconds_per_level=0.2), 60),
}


def broken_rules_in(request: PlanRequest, options: tuple[PlanOption, ...]) -> list[Violation]:
    """Each option is checked against the limit it was allowed."""
    return [
        violation
        for option in options
        for violation in PlanValidator.validate(
            request.model_copy(update={"longer_days": option.longer_days}), option.plan
        )
    ]


def describe(option: PlanOption) -> str:
    longer: LongerDays | None = option.longer_days
    if longer is None:
        return option.kind.replace("_", " ")
    return f"longer days: up to {longer.extra_minutes} extra min a day until {longer.until:%a %d %b}"


def print_plan(request: PlanRequest, plan: Plan) -> None:
    tz = request.preferences.tz
    titles = {task.id: task.title for task in request.tasks}
    rows = [(s.start, s.end, titles[s.task_id]) for s in plan.sessions]
    planned_days = {start.astimezone(tz).date() for start, _, _ in rows}
    planned_days.add(request.now.astimezone(tz).date())
    rows += [
        (block.start, block.end, f"[{block.title}]")
        for block in request.fixed
        if block.start.astimezone(tz).date() in planned_days
    ]
    by_day = defaultdict(list)
    for start, end, title in sorted(rows):
        local = start.astimezone(tz)
        by_day[local.date()].append(f"{local:%H:%M}-{end.astimezone(tz):%H:%M}  {title}")
    for day, lines in by_day.items():
        print(f"    {day:%a %d %b}")
        for line in lines:
            print(f"      {line}")
    for entry in plan.unscheduled:
        print(f"    Doesn't fit: {titles[entry.task_id]}, {entry.minutes} min ({entry.reason})")


def print_score(request: PlanRequest, plan: Plan) -> None:
    score = PlanScorer.score(request, plan)
    parts = {
        "hard work outside focus hours": f"{score.unfocused_minutes} min",
        "left to the due date": f"{score.due_day_minutes} min",
        "hard work late in the evening": f"{score.evening_minutes} min",
        "extra sessions": str(score.extra_sessions),
        "sessions too short": str(score.short_sessions),
        "beyond a 4-hour day": f"{score.crowded_minutes} min",
    }
    shown = ", ".join(f"{name}: {value}" for name, value in parts.items() if value[0] != "0")
    print(f"    Comfort {score.percent:.0f}%" + (f" ({shown})" if shown else ""))


def importance_kept(request: PlanRequest, plan: Plan) -> tuple[int, int]:
    """Importance of fully scheduled tasks, out of the total."""
    incomplete = {entry.task_id for entry in plan.unscheduled}
    total = sum(task.importance for task in request.tasks)
    kept = sum(task.importance for task in request.tasks if task.id not in incomplete)
    return kept, total


def deadlines_met(request: PlanRequest, plan: Plan) -> tuple[int, int]:
    incomplete = {entry.task_id for entry in plan.unscheduled}
    due = [task for task in request.tasks if task.deadline]
    return sum(task.id not in incomplete for task in due), len(due)


def random_request(rng: random.Random) -> PlanRequest:
    prefs = PlanPreferences(
        horizon_days=rng.choice([1, 3, 7, 14]),
        slot_minutes=rng.choice([5, 15, 30]),
        min_break_minutes=rng.choice([0, 0, 5, 15, 30]),
        max_daily_minutes=rng.choice([120, 240, 480, 840]),
    )
    # Late March 2027 is included because the clocks change on the 28th.
    monday = rng.choice([datetime(2027, 1, 4), datetime(2027, 3, 22), datetime(2027, 3, 27)])
    now = monday.replace(tzinfo=prefs.tz) + timedelta(minutes=rng.randrange(24 * 60))

    def soon(latest_hours: int) -> datetime:
        return now + timedelta(minutes=rng.randrange(-120, latest_hours * 60))

    fixed = []
    for number in range(rng.randrange(12)):
        start = soon(24 * prefs.horizon_days)
        length = timedelta(minutes=rng.randrange(10, 600))
        fixed.append(FixedBlock(title=f"Event {number}", start=start, end=start + length))

    tasks = []
    for number in range(1, rng.randrange(2, 25)):
        shortest = rng.choice([15, 30, 45, 60])
        tasks.append(
            PlanTask(
                id=number,
                title=f"Task {number}",
                remaining_minutes=rng.randrange(5, 500),
                importance=rng.randint(1, 5),
                difficulty=rng.randint(1, 5),
                deadline=soon(200) if rng.random() < 0.6 else None,
                earliest_start=soon(72) if rng.random() < 0.3 else None,
                splittable=rng.random() < 0.5,
                min_session_minutes=shortest,
                max_session_minutes=shortest + rng.randrange(0, 120),
            )
        )
    return PlanRequest(now=now, tasks=tuple(tasks), fixed=tuple(fixed), preferences=prefs)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--random", type=int, help="random cases to try per scheduler")
    parser.add_argument("--seed", type=int, default=2027, help="seed for the random cases")
    parser.add_argument("--quiet", action="store_true", help="only print the summary")
    parser.add_argument("--only", default="", help="only scenarios starting with this name")
    options = parser.parse_args()

    scenarios = [s for s in load_scenarios() if s.name.startswith(options.only)]
    if not scenarios:
        parser.error(f"no scenario starts with '{options.only}'")
    failed = False
    for name, schedule in SCHEDULERS.items():
        broken_rules = met = due = kept = total = 0
        results = []
        for scenario in scenarios:
            options_found = schedule(scenario.request)
            # The scorecard compares plans that keep to the user's limit.
            plan = next(o.plan for o in options_found if o.longer_days is None)
            violations = broken_rules_in(scenario.request, options_found)
            unmet = unmet_expectations(scenario, plan)
            if name == "metis":
                unmet += unmet_options(scenario, options_found)
            broken_rules += len(violations)

            scenario_met, scenario_due = deadlines_met(scenario.request, plan)
            scenario_kept, scenario_total = importance_kept(scenario.request, plan)
            met, due = met + scenario_met, due + scenario_due
            kept, total = kept + scenario_kept, total + scenario_total

            required = name == "metis" or scenario.needs == "baseline"
            if violations or (unmet and required):
                outcome, failed = "FAIL", True
            else:
                outcome = "not met, needs Metis" if unmet else "ok"
            comfort = PlanScorer.score(scenario.request, plan).percent
            results.append((scenario.name, outcome, comfort))

            if not options.quiet:
                print(f"\n{scenario.name}: {scenario.description}")
                for option in options_found:
                    if len(options_found) > 1:
                        print(f"  ({describe(option)})")
                    print_plan(scenario.request, option.plan)
                    print_score(scenario.request, option.plan)
            if violations or unmet:
                for message in [v.message for v in violations] + unmet:
                    print(f"    -> {message}")

        print(f"\n=== {name} ===")
        for scenario_name, outcome, comfort in results:
            print(f"  {scenario_name:<36}{outcome:<24}comfort {comfort:.0f}%")
        print(f"  Hard rules broken: {broken_rules}")
        print(f"  Deadlines met:     {met} of {due}")
        print(f"  Importance kept:   {kept} of {total}")

        stress, cases = RANDOM_SCHEDULERS[name]
        cases = cases if options.random is None else options.random
        rng = random.Random(options.seed)
        bad = []
        for number in range(cases):
            request = random_request(rng)
            violations = broken_rules_in(request, stress(request))
            if violations:
                bad.append((number, violations[0]))
        print(f"  Random cases:      {cases - len(bad)} of {cases} valid")
        for number, violation in bad[:5]:
            print(f"    case {number}: {violation.rule}: {violation.message}")
        failed = failed or bool(bad)

    print("\nFAILED" if failed else "\nEverything expected to work so far does.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
