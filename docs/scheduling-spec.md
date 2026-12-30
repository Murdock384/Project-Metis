# Metis scheduling rules

What the scheduler must do, in plain language. The scenarios at the end decide whether it is correct, so change this document first when a rule changes.

## Words

| Word | Meaning |
|---|---|
| Task | Work to get done, with an estimate and maybe a deadline |
| Session | A block of time for working on a task. A task can have several |
| Commitment | Something at a fixed time, such as a lecture |
| Pinned | The scheduler must not move it. Anything placed by hand is pinned |
| Proposal | A suggested change. Nothing moves until the user approves it |

## Rules that are never broken

1. Nothing is scheduled in the past.
2. Nothing overlaps, and the user's minimum break is kept on both sides of a session.
3. Pinned sessions, commitments and trips do not move.
4. Sessions stay within working hours and the daily limit. The limit counts task work only: sessions already on the calendar count, but lectures, meetings and a job don't. The default is 5 hours.
5. A session never starts before the task's earliest start or ends after its deadline.
6. A task is split only if the user allows it, within its shortest and longest session length. One shorter session is allowed if it finishes the task.
7. Sessions of the same task are at least 15 minutes apart.
8. Work that doesn't fit is always reported, with the number of minutes and a reason.

## What makes one plan better than another

In this order. A lower item never costs a higher one.

1. Least work missing its deadline, counting important tasks more
2. Least other work left out
3. Fewest and smallest changes to the existing plan (when replanning)
4. Best comfort score, explained below

The first three are strict: a lower one never costs a higher one. Comfort is a balance instead, because no single preference is worth a silly plan.

Disliked categories can affect when a task happens, never whether it happens.

## When time is tight

Metis first plans within the user's own daily limit. If all deadline work fits and is finished before the day it is due, that is the only plan. Otherwise it shows these options, in this order, and recommends none of them:

1. **Work longer days** (`longer_days`). The smallest increase, in one-hour steps, that gives the best result for deadlines.
2. **Keep my hours, protect the most important** (`protect_important`). The most important deadline work is planned first, then the next most important, and so on.
3. **Keep my hours, fit the most** (`fit_most`). Minutes times importance, so a long, less important task can win over part of a crucial one.

- If 2 and 3 leave out the same work, they are shown once, as `normal_hours`.
- Longer days are offered only if they get more deadline work done or finish it earlier. They use as little extra time as possible and stop at the last tight deadline.
- With longer days, there are at most 8 hours of task work, and at most 10 hours including commitments within working hours. The start and end of the working day never move.
- Longer days are only ever a suggestion. The saved limit doesn't change.

## Missed sessions

- Halfway through with no response: the session needs a check-in, and a new plan is available to look at.
- 30 minutes after the end with no response: it is recorded as missed, marked as assumed. The user can correct it.
- Completed minutes are always kept. Only the remaining work is rescheduled.

## The comfort score

A plan loses points for each part below. The score is a percentage: 100% means no points lost, 0% means the most that could be lost. Missed deadlines are always reported separately, so a comfortable plan can't hide one.

| Part | Loses points for | Points |
|---|---|---|
| Focus hours | Hard work outside focus hours | 6 per minute for difficulty 4, 12 for difficulty 5 |
| Slack | Work left to the day it is due, unless that is today | 4 per minute, times importance |
| Late evenings | Hard work after 20:00, or after the focus hours if those end later | 4 per minute for difficulty 4, 8 for difficulty 5 |
| Scraps | Splitting a task more, and sessions under its minimum length | 300 per extra session, 300 more if too short |
| Crowded days | Work that takes a day beyond 4 hours, commitments included | 5 per minute |
| Timing | Doing things later | 1 per minute for each day waited (2 with a deadline), plus a little for later in the day |

The weights are our choice, not taken from research. They are in `backend/app/core/scheduling/plan_score.py`. Metis aims for this score, so a higher score than the baseline is not proof of a better plan. The blind comparison tests that.

The approach follows SelfPlanner (Refanidis & Yorke-Smith 2010), which adds up preferences and compares plans with the best possible score. Unlike SelfPlanner, Metis keeps deadlines and coverage strict.

Not used yet: ranking rule 3 (fewest changes), which arrives with replanning, and liked or disliked categories.

## Scenarios

Scenarios 1–21 are files in `backend/evaluation/scenarios/`.

| # | Situation | Must happen | Status |
|---|---|---|---|
| 1 | It is 11:24 | First slot is 11:30, not this morning | Passing |
| 2 | Dentist 07:30–10:00, work starts at 08:00 | Task starts at 10:00 | Passing |
| 3 | The first seven days are full | Task goes on day eight, not dropped | Passing |
| 4 | Form due today, bigger assignment due Friday | Form first, both fit | Passing |
| 5 | Six hours of thesis, two hours at most per session | Three sessions | Passing |
| 6 | Ten hours due tomorrow, four-hour daily limit | Eight hours planned, two reported | Passing |
| 7 | Ten-hour task that may not be split | Not scheduled; suggests splitting | Passing |
| 8 | The deadline has passed | Handed back to the user, not scheduled late | Passing |
| 9 | Task in a disliked category | Still scheduled | Passing |
| 10 | Hard task at 14:00, due in four days | Waits for focus hours | Passing |
| 11 | Two tasks, room for one | The important one wins, even if due later | Passing |
| 12 | Three hours of work due Friday | Finished by Tuesday | Passing |
| 13 | Twelve hours due in five days | At most four hours a day | Passing |
| 14 | Form due 17:30, lecture 14:00–17:00 | Done at 11:30, not in the last gap | Passing |
| 15 | Three hours already planned today, plus a lecture | The planned session uses up the limit, the lecture doesn't | Passing |
| 16 | Ten hours due Wednesday, four-hour limit | Uses Wednesday, or one longer hour a day to finish on Tuesday | Passing |
| 17 | Plenty of time | One plan, nothing to choose | Passing |
| 18 | Far too much due tomorrow | Longer days stop at the ceiling and end tomorrow | Passing |
| 19 | A hard task and an easier, more important one | The hard one gets the focus hours | Passing |
| 20 | A 15-minute gap in the focus hours | The task stays in one piece | Passing |
| 21 | Focus hours from 19:00 to 22:00 | Hard work goes there, late or not | Passing |
| 22 | Urgent task added to a full day | Moves only what it must; pinned items stay | Day 3 |
| 23 | 30 of 90 minutes done, then stopped | Exactly 60 minutes are rescheduled | Day 3 |
| 24 | Missed session, nothing free later today | "Later today" is not offered | Day 3 |
| 25 | Gym session moves | Its trip moves too, in the same proposal | Day 4 |

## Sample weeks

Realistic weeks where the rules compete. The expectations were written before the scheduler was run on them. See them with `uv run python -m evaluation.check --only week --random 0`.

| Week | A sensible plan | First result | After the rule changes (30 Dec 2026) |
|---|---|---|---|
| 1 Student | Everything fits, thesis in the mornings, nothing on the last day | Met | Met |
| 2 Exams, overloaded | The user chooses: work longer, drop the report, or cut some revision | Not met: cut 2 hours of exam A to fit the report | Met |
| 3 Full-time job | Short chores fit around work | Not met: work used up the whole daily limit | Met |
| 4 Ten errands | Done by Wednesday, no marathon day | Met | Met |
| 5 Late start | Tight, but all of it fits, with the essay done by Thursday night | Met, but the essay ended exactly at its deadline | Met |
| My week (`my_week.toml`) | All 15 tasks fit, no scraps, no hard work after 20:00 | Not met: 15-minute sessions, lab report at 20:00 | Met |

Two inputs changed with the rules. Week 2's limit went from 6 to 5.5 hours, because everything fits exactly once exams stop counting toward the limit. Week 5 keeps a 6-hour limit instead of the new 5-hour default.

## Proposal format for the app

Each option lists only what changes. Anything not listed stays where it is. All times are UTC.

```json
{
  "id": 12, "status": "pending", "trigger": "missed_session",
  "options": [{
    "id": "later_today", "recommended": true,
    "changes": [
      {"type": "moved", "event_id": 41, "title": "Thesis writing",
       "before": {"start": "2027-01-05T09:00:00Z", "end": "2027-01-05T10:30:00Z"},
       "after":  {"start": "2027-01-05T15:00:00Z", "end": "2027-01-05T16:30:00Z"}},
      {"type": "added", "event_id": null, "title": "Submit form", "before": null,
       "after":  {"start": "2027-01-05T13:00:00Z", "end": "2027-01-05T13:30:00Z"}}
    ],
    "deadlines": [{"task_id": 7, "status": "tight", "spare_minutes": 45}],
    "unscheduled": []
  }]
}
```

Change types: `added`, `moved`, `resized`, `removed`.
