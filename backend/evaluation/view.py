"""Opens a sample week as a calendar: uv run python -m evaluation.view my_week

Shows the task list and every plan side by side in the browser. The page is a
temporary file; nothing is saved in the project or the database.
"""

import argparse
import tempfile
import webbrowser
from datetime import datetime, timedelta
from html import escape
from pathlib import Path

from app.core.scheduling.baseline import BaselineScheduler
from app.core.scheduling.plan_options import PlanOptions
from app.core.scheduling.plan_score import PlanScorer
from app.core.scheduling.types import Plan, PlanRequest, PlanTask
from evaluation.check import describe
from evaluation.scenarios import load_scenarios

PIXELS_PER_HOUR = 62

STYLE = """
:root { --bg:#f7f7f5; --card:#fff; --ink:#22252b; --soft:#686d78; --line:#e3e3df;
  --hard:#c2410c; --normal:#2563a8; --light:#3f7d58; --fixed:#e6e6e3; --focus:#fff3cf; }
* { box-sizing:border-box } body { margin:0; padding:24px; background:var(--bg);
  color:var(--ink); font:14px/1.45 system-ui,sans-serif }
h1 { font-size:22px; margin:0 0 4px } h2 { font-size:16px; margin:28px 0 8px }
p { margin:0 0 12px; color:var(--soft) }
table { border-collapse:collapse; width:100%; background:var(--card) }
th,td { text-align:left; padding:6px 10px; border-bottom:1px solid var(--line) }
th { color:var(--soft); font-weight:600; font-size:12px } tr.on td { background:#eef3fb }
.dot { display:inline-block; width:10px; height:10px; border-radius:3px; margin-right:8px }
.hard { background:var(--hard) } .normal { background:var(--normal) }
.light { background:var(--light) } .bad { color:#b42318; font-weight:600 }
.tabs { display:flex; gap:8px; margin:0 0 10px; flex-wrap:wrap }
.tabs button { font:inherit; padding:7px 14px; border:1px solid var(--line); border-radius:8px;
  background:var(--card); cursor:pointer }
.tabs button[aria-pressed=true] { background:var(--ink); color:#fff }
.key { display:flex; gap:18px; flex-wrap:wrap; color:var(--soft); margin:0 0 10px }
.key .dot { margin-right:6px } .scroll { overflow-x:auto }
.week { display:grid; grid-template-columns:48px repeat(var(--days),minmax(130px,1fr));
  min-width:980px; background:var(--card); border:1px solid var(--line) }
.head { padding:8px; font-weight:600; border-bottom:1px solid var(--line);
  border-left:1px solid var(--line) }
.head small { display:block; font-weight:400; color:var(--soft) }
.day,.hours { position:relative } .day { border-left:1px solid var(--line) }
.hour { position:absolute; left:0; right:0; border-top:1px solid var(--line) }
.hours span { position:absolute; right:6px; font-size:11px; color:var(--soft) }
.focus { position:absolute; left:0; right:0; background:var(--focus) }
.block { position:absolute; left:3px; right:3px; border-radius:5px; padding:2px 6px;
  overflow:hidden; font-size:12px; line-height:1.25; color:#fff; border:1px solid #fff }
.block.fixed { background:var(--fixed); color:#55585f } .block.tiny { padding:0 6px;
  font-size:10px; line-height:1; white-space:nowrap }
.block.on { outline:3px solid #111 } .block time { opacity:.85; font-size:11px }
"""

SCRIPT = """
const show = n => {
  document.querySelectorAll('[data-plan]').forEach(e => e.hidden = e.dataset.plan !== n);
  document.querySelectorAll('.tabs button').forEach(b =>
    b.setAttribute('aria-pressed', b.dataset.show === n));
};
document.querySelectorAll('.tabs button').forEach(b => b.onclick = () => show(b.dataset.show));
document.querySelectorAll('[data-task]').forEach(e => {
  const mark = on => document.querySelectorAll(`[data-task="${e.dataset.task}"]`)
    .forEach(x => x.classList.toggle('on', on));
  e.onmouseenter = () => mark(true); e.onmouseleave = () => mark(false);
});
show('0');
"""


def kind(task: PlanTask) -> str:
    if task.difficulty >= 4:
        return "hard"
    return "light" if task.difficulty <= 2 else "normal"


def length(minutes: int) -> str:
    hours, rest = divmod(minutes, 60)
    return " ".join(part for part in (f"{hours}h" * bool(hours), f"{rest}m" * bool(rest)) if part)


def task_table(request: PlanRequest, plan: Plan) -> str:
    tz = request.preferences.tz
    missing = {entry.task_id: entry.minutes for entry in plan.unscheduled}
    latest = datetime.max.replace(tzinfo=tz)
    rows = []
    for task in sorted(request.tasks, key=lambda t: (t.deadline or latest, -t.importance)):
        sessions = [s for s in plan.sessions if s.task_id == task.id]
        when = "<br>".join(
            f"{s.start.astimezone(tz):%a %H:%M}–{s.end.astimezone(tz):%H:%M}" for s in sessions
        )
        if task.id in missing:
            when += f'<div class="bad">{length(missing[task.id])} doesn\'t fit</div>'
        due = f"{task.deadline.astimezone(tz):%a %d %b, %H:%M}" if task.deadline else "No deadline"
        rows.append(
            f'<tr data-task="{task.id}"><td><span class="dot {kind(task)}"></span>'
            f"{escape(task.title)}</td><td>{length(task.remaining_minutes)}</td>"
            f"<td>{task.importance}/5</td><td>{task.difficulty}/5</td><td>{due}</td>"
            f"<td>{when}</td></tr>"
        )
    return (
        "<table><tr><th>Task</th><th>Time needed</th><th>Importance</th><th>Difficulty</th>"
        f"<th>Due</th><th>Planned for</th></tr>{''.join(rows)}</table>"
    )


def calendar(request: PlanRequest, plan: Plan) -> str:
    prefs = request.preferences
    tz = prefs.tz
    tasks = {task.id: task for task in request.tasks}
    items = [(b.start, b.end, b.title, None) for b in request.fixed]
    items += [(s.start, s.end, tasks[s.task_id].title, tasks[s.task_id]) for s in plan.sessions]
    today = request.now.astimezone(tz).date()
    last = max([s.end.astimezone(tz).date() for s in plan.sessions], default=today)
    count = max(min(7, prefs.horizon_days), (last - today).days + 1)
    first_hour, last_hour = prefs.work_start_hour, prefs.work_end_hour

    def top(hours: float) -> float:
        return (hours - first_hour) * PIXELS_PER_HOUR

    height = top(last_hour)
    hours = range(first_hour, last_hour)
    heads, columns = ['<div class="head"></div>'], [
        f'<div class="hours" style="height:{height}px">'
        + "".join(f'<span style="top:{top(h)}px">{h}:00</span>' for h in hours)
        + "</div>"
    ]
    focus_top = top(max(first_hour, prefs.peak_focus_start_hour))
    focus_height = max(0, top(min(last_hour, prefs.peak_focus_end_hour)) - focus_top)
    for offset in range(count):
        day = today + timedelta(days=offset)
        worked = 0
        parts = [f'<div class="focus" style="top:{focus_top}px;height:{focus_height}px"></div>']
        parts += [f'<div class="hour" style="top:{top(h)}px"></div>' for h in hours]
        for start, end, title, task in items:
            start, end = start.astimezone(tz), end.astimezone(tz)
            if not start.date() <= day <= end.date():
                continue
            begin = start.hour + start.minute / 60 if start.date() == day else 0
            finish = end.hour + end.minute / 60 if end.date() == day else 24
            begin, finish = max(begin, first_hour), min(finish, last_hour)
            if finish <= begin:
                continue
            minutes = round((finish - begin) * 60)
            worked += minutes if task else 0
            size = "tiny" if minutes < 30 else ""
            time = "" if minutes < 45 else f"<br><time>{start:%H:%M}–{end:%H:%M}</time>"
            look = kind(task) if task else "fixed"
            link = f'data-task="{task.id}"' if task else ""
            tip = escape(f"{title}, {start:%H:%M}–{end:%H:%M}", quote=True)
            parts.append(
                f'<div class="block {look} {size}" {link} title="{tip}" '
                f'style="top:{top(begin)}px;height:{(finish - begin) * PIXELS_PER_HOUR}px">'
                f"{escape(title)}{time}</div>"
            )
        summary = f"{length(worked)} of tasks" if worked else "No tasks"
        heads.append(f'<div class="head">{day:%a %d %b}<small>{summary}</small></div>')
        columns.append(f'<div class="day" style="height:{height}px">{"".join(parts)}</div>')
    return (
        f'<div class="scroll"><div class="week" style="--days:{count}">'
        f"{''.join(heads + columns)}</div></div>"
    )


def page(
    name: str,
    description: str,
    request: PlanRequest,
    plans: list[tuple[str, Plan]],
    show_score: bool = True,
) -> str:
    tabs, bodies = [], []
    for number, (label, plan) in enumerate(plans):
        score = PlanScorer.score(request, plan)
        tabs.append(f'<button data-show="{number}">{escape(label)}</button>')
        summary = (
            f"<p>Comfort {score.percent:.0f}% · hard work outside "
            f"focus hours: {length(score.unfocused_minutes) or 'none'} · hard work late in the "
            f"evening: {length(score.evening_minutes) or 'none'}</p>"
        )
        bodies.append(
            f'<section data-plan="{number}">{summary * show_score}{calendar(request, plan)}'
            f"<h2>Tasks</h2>{task_table(request, plan)}</section>"
        )
    return (
        '<!DOCTYPE html><html lang="en"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{escape(name)}</title><style>{STYLE}</style><h1>{escape(name)}</h1>"
        f"<p>{escape(description)}. Point at a task to highlight it.</p>"
        f'<div class="tabs">{"".join(tabs)}</div><div class="key">'
        '<span><span class="dot hard"></span>Hard task (4–5)</span>'
        '<span><span class="dot normal"></span>Medium (3)</span>'
        '<span><span class="dot light"></span>Easy (1–2)</span>'
        '<span><span class="dot" style="background:var(--fixed)"></span>Already on the '
        'calendar</span><span><span class="dot" style="background:#f5dc8a"></span>Focus hours'
        f"</span></div>{''.join(bodies)}<script>{SCRIPT}</script></html>"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", nargs="?", default="my_week", help="the scenario to show")
    parser.add_argument("--no-open", action="store_true", help="only write the page")
    options = parser.parse_args()
    scenario = next((s for s in load_scenarios() if s.name.startswith(options.name)), None)
    if scenario is None:
        parser.error(f"no scenario starts with '{options.name}'")

    request = scenario.request
    found = PlanOptions.build(request)
    plans = [
        ("Metis" if len(found) == 1 else f"Metis: {describe(option)}", option.plan)
        for option in found
    ]
    plans.append(("Baseline (simple comparison)", BaselineScheduler.plan(request)))
    target = Path(tempfile.gettempdir()) / f"metis_{scenario.name}.html"
    target.write_text(page(scenario.name, scenario.description, request, plans), encoding="utf-8")
    print(f"Saved to {target}")
    if not options.no_open:
        webbrowser.open(target.as_uri())


if __name__ == "__main__":
    main()
