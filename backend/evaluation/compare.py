"""Blind comparison: uv run python -m evaluation.compare --name David

Shows two plans for each sample week as A and B, in random order and without
scores, and asks which one you would rather follow. Answers are added to
evaluation/results/comparisons.jsonl.
"""

import argparse
import json
import random
import tempfile
import webbrowser
from datetime import UTC, datetime
from pathlib import Path

from app.core.scheduling.baseline import BaselineScheduler
from app.core.scheduling.plan_score import PlanScorer
from app.core.scheduling.solver import MetisScheduler
from app.core.scheduling.types import Plan
from evaluation.scenarios import Scenario, load_scenarios
from evaluation.view import page

RESULTS = Path(__file__).parent / "results" / "comparisons.jsonl"
CHOICES = {"a": "A", "b": "B", "s": "same"}


def show(scenario: Scenario, number: int, plans: dict[str, Plan]) -> None:
    # The week's description says what a good plan does, so it stays hidden.
    html = page(
        f"Week {number}",
        "Which plan would you rather follow, A or B?",
        scenario.request,
        [(f"Plan {letter}", plan) for letter, plan in plans.items()],
        show_score=False,
    )
    target = Path(tempfile.gettempdir()) / f"metis_blind_{number}.html"
    target.write_text(html, encoding="utf-8")
    webbrowser.open(target.as_uri())


def ask() -> tuple[str, str]:
    while (answer := input("Which would you follow? [a / b / s = no difference] ").lower()) not in (
        CHOICES
    ):
        pass
    return CHOICES[answer], input("Why? ").strip()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name", required=True, help="who is answering")
    options = parser.parse_args()

    weeks = [s for s in load_scenarios() if s.name.startswith(("week", "my_week"))]
    random.shuffle(weeks)
    answers = []
    for number, scenario in enumerate(weeks, start=1):
        print(f"\nWeek {number} of {len(weeks)}: planning...")
        made = {
            "metis": MetisScheduler.plan(scenario.request),
            "baseline": BaselineScheduler.plan(scenario.request),
        }
        order = random.sample(sorted(made), 2)
        show(scenario, number, {"A": made[order[0]], "B": made[order[1]]})
        choice, reason = ask()
        preferred = "same" if choice == "same" else order["AB".index(choice)]
        answers.append(preferred)
        RESULTS.parent.mkdir(exist_ok=True)
        with RESULTS.open("a", encoding="utf-8") as file:
            record = {
                "answered_at": datetime.now(UTC).isoformat(timespec="seconds"),
                "name": options.name,
                "week": scenario.name,
                "preferred": preferred,
                "reason": reason,
                "scores": {
                    name: round(PlanScorer.score(scenario.request, plan).percent, 1)
                    for name, plan in made.items()
                },
            }
            file.write(json.dumps(record, ensure_ascii=False) + "\n")

    print("\nDone. You preferred:")
    for name in ("metis", "baseline", "same"):
        print(f"  {name:<10}{answers.count(name)}")


if __name__ == "__main__":
    main()
