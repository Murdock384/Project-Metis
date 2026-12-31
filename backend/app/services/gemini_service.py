"""Turns a typed or spoken request into structured task drafts with Gemini.

Gemini only interprets what the user said. It never picks times for flexible
tasks and never sees the calendar; that is the solver's job.

Gemini works in the user's local time without an offset. Times are converted
here, so the rest of the backend only sees times with a timezone.
"""

import base64
import json
import logging
import time as clock
import uuid
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from google import genai
from google.genai import types

from app.core.config import settings
from app.schemas.assistant import MAX_DRAFTS, ChatTurn, Draft

logger = logging.getLogger(__name__)

CATEGORIES = [
    "Study",
    "Work",
    "Health",
    "Creative",
    "Social",
    "Personal",
    "Errand",
    "Relaxation",
    "Other",
]
PREFERRED_TIMES = ["morning", "afternoon", "evening"]
GUESSABLE_FIELDS = [
    "estimated_minutes",
    "urgency",
    "difficulty",
    "category",
    "fixed_start",
    "earliest_start",
    "deadline",
    "preferred_time",
]
HISTORY_TURNS = 10
# Seconds to wait before each new attempt when Gemini is overloaded.
BUSY_RETRY_DELAYS = (1.0, 2.0)

_NULLABLE_DATETIME = {
    "type": ["string", "null"],
    "description": "Local time as YYYY-MM-DDTHH:MM, without an offset, or null.",
}

RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "transcript": {
            "type": ["string", "null"],
            "description": "Exact words of the recording, or null without a recording.",
        },
        "reply": {"type": "string"},
        "question": {"type": ["string", "null"]},
        "tasks": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": ["string", "null"]},
                    "title": {"type": "string"},
                    "estimated_minutes": {"type": "integer"},
                    "urgency": {"type": "integer", "description": "1 (low) to 5 (high)"},
                    "difficulty": {"type": "integer", "description": "1 (easy) to 5 (hard)"},
                    "category": {"type": "string", "enum": CATEGORIES},
                    "fixed_start": _NULLABLE_DATETIME,
                    "earliest_start": _NULLABLE_DATETIME,
                    "deadline": _NULLABLE_DATETIME,
                    "preferred_time": {"type": "string", "enum": ["any", *PREFERRED_TIMES]},
                    "guessed": {
                        "type": "array",
                        "items": {"type": "string", "enum": GUESSABLE_FIELDS},
                    },
                },
                "required": [
                    "id",
                    "title",
                    "estimated_minutes",
                    "urgency",
                    "difficulty",
                    "category",
                    "fixed_start",
                    "earliest_start",
                    "deadline",
                    "preferred_time",
                    "guessed",
                ],
            },
        },
    },
    "required": ["transcript", "reply", "question", "tasks"],
}

SYSTEM_INSTRUCTION = f"""\
You are the planning assistant inside Metis, a scheduling app. You turn what the
user types or says into a list of tasks. A separate scheduling engine then picks
the times and the user confirms them, so you never schedule or save anything.

You receive JSON with the current local time, a list of upcoming dates, the
user's working hours, the conversation so far, the current drafts and the new
message. The message may instead be, or be accompanied by, an audio recording.

Return the complete updated list of tasks:
- Keep every current draft the user did not ask to change or remove, with its id
  and its values unchanged. Use a null id for a new task.
- Tasks mentioned earlier in the conversation that are not in the current drafts
  were already saved or discarded. Do not bring them back unless asked.
- Make one task per distinct activity. Write short titles in the user's language.
- Return at most {MAX_DRAFTS} tasks.

Fill in the times like this:
- fixed_start: only when the user gives an exact start time, such as "dentist
  at 3pm". Never choose one yourself.
- deadline: when the task must be finished. "By Friday" with no time means
  Friday at 23:59. "Before Friday" excludes Friday itself, so use Friday at 00:00.
- earliest_start: when the task can't begin before a moment. For "on Tuesday"
  with no time, set earliest_start to Tuesday 00:00 and deadline to Tuesday 23:59.
- preferred_time: a loose part of the day, such as "in the morning"; else "any".
- Take dates from the list of upcoming dates. A weekday means its next occurrence.

Estimate estimated_minutes, urgency, difficulty and category when they are not
given. List in "guessed" every field you estimated or were unsure about.

reply: one or two short, friendly sentences about what you understood. Do not
state times you were not given, and do not say anything is scheduled or saved.
question: one short question, only if the answer would really change the plan;
else null. Still return your best drafts alongside it.
transcript: the exact words of the recording. If there is no intelligible speech,
use an empty string and do not invent tasks.

If the message is not about planning, say briefly what you can help with and
return the current drafts unchanged.
"""


class AssistantError(Exception):
    """A failure with a status code and a message that is safe to show."""

    def __init__(self, status_code: int, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.message = message


@dataclass
class Audio:
    data: bytes
    mime_type: str


@dataclass
class Interpretation:
    transcript: str | None
    reply: str
    question: str | None
    drafts: list[Draft]


def interpret(
    message: str,
    history: list[ChatTurn],
    drafts: list[Draft],
    audio: Audio | None,
    now: datetime,
    tz: ZoneInfo,
    work_hours: tuple[int, int],
) -> Interpretation:
    now = now.astimezone(tz)
    context = {
        "now": now.strftime("%Y-%m-%dT%H:%M"),
        "weekday": now.strftime("%A"),
        "timezone": tz.key,
        "upcoming_dates": [
            (now + timedelta(days=offset)).strftime("%A %Y-%m-%d") for offset in range(15)
        ],
        "working_hours": f"{work_hours[0]:02d}:00-{work_hours[1]:02d}:00",
        "conversation": [turn.model_dump() for turn in history[-HISTORY_TURNS:]],
        "current_drafts": [_to_context(draft, tz) for draft in drafts],
        "message": message or None,
        "has_recording": audio is not None,
    }
    parts: list[dict] = [{"type": "text", "text": json.dumps(context, ensure_ascii=False)}]
    if audio is not None:
        parts.append(
            {
                "type": "audio",
                "data": base64.b64encode(audio.data).decode("ascii"),
                "mime_type": audio.mime_type,
            }
        )
    return _parse(_generate(parts), drafts, tz, has_audio=audio is not None)


def _to_context(draft: Draft, tz: ZoneInfo) -> dict:
    values = draft.model_dump(mode="json")
    for name in ("fixed_start", "earliest_start", "deadline"):
        moment = getattr(draft, name)
        values[name] = moment and moment.astimezone(tz).strftime("%Y-%m-%dT%H:%M")
    return values


def _generate(parts: list[dict]) -> str:
    if not settings.gemini_api_key:
        raise AssistantError(
            503, "The assistant isn't set up yet. Add GEMINI_API_KEY to backend/.env."
        )
    try:
        # The SDK's own retries obey Google's Retry-After, which leaves the user
        # waiting 30 silent seconds, so they are off and _create retries instead.
        client = genai.Client(
            api_key=settings.gemini_api_key,
            http_options=types.HttpOptions(retry_options=types.HttpRetryOptions(attempts=1)),
        )
        interaction = _create(
            client,
            model=settings.gemini_model,
            input=parts,
            system_instruction=SYSTEM_INSTRUCTION,
            response_format={
                "type": "text",
                "mime_type": "application/json",
                "schema": RESPONSE_SCHEMA,
            },
            generation_config={"thinking_level": "low"},
            # Interactions are kept by Google unless told otherwise.
            store=False,
            timeout=settings.gemini_timeout_seconds,
        )
        text = interaction.output_text
    except Exception as error:
        raise _to_assistant_error(error) from error
    if not text:
        raise AssistantError(502, "The assistant returned an empty answer. Please try again.")
    return text


def _create(client: genai.Client, **request):
    for delay in BUSY_RETRY_DELAYS:
        try:
            return client.interactions.create(**request)
        except Exception as error:
            if _status(error) != 503:
                raise
            clock.sleep(delay)
    return client.interactions.create(**request)


def _status(error: Exception) -> int | None:
    return getattr(error, "status_code", None) or getattr(error, "code", None)


def _to_assistant_error(error: Exception) -> AssistantError:
    """The SDK keeps its error classes for this API in a private module, so
    this goes by status code and class name instead of importing them."""
    status = _status(error)
    logger.warning("Gemini request failed: %s (status %s)", type(error).__name__, status)

    if isinstance(error, TimeoutError) or "Timeout" in type(error).__name__ or status in (408, 504):
        return AssistantError(504, "The assistant took too long to answer. Please try again.")
    if status in (401, 403) or "api key" in str(error).lower():
        return AssistantError(503, "Gemini rejected the API key. Check GEMINI_API_KEY.")
    if status == 402:
        return AssistantError(
            503, "The Gemini project is out of credit. Check its billing in Google AI Studio."
        )
    if status == 404:
        return AssistantError(
            503, f"Gemini model '{settings.gemini_model}' isn't available. Check GEMINI_MODEL."
        )
    if status == 503:
        return AssistantError(503, "Gemini is busy right now. Please try again in a moment.")
    if status == 429:
        return AssistantError(429, "The Gemini usage limit was reached. Try again in a minute.")
    return AssistantError(502, "The assistant couldn't be reached. Please try again.")


def _parse(text: str, current: list[Draft], tz: ZoneInfo, has_audio: bool) -> Interpretation:
    try:
        raw = json.loads(text)
        transcript = (raw.get("transcript") or "").strip()
        if has_audio and not transcript:
            raise AssistantError(422, "I couldn't hear anything in that recording.")

        unused_ids = {draft.id for draft in current}
        drafts = []
        for item in raw["tasks"][:MAX_DRAFTS]:
            draft_id = item.get("id")
            if draft_id in unused_ids:
                unused_ids.remove(draft_id)
            else:
                draft_id = uuid.uuid4().hex[:12]
            drafts.append(_to_draft(item, draft_id, tz))

        return Interpretation(
            transcript=transcript if has_audio else None,
            reply=str(raw["reply"]).strip(),
            question=(raw.get("question") or "").strip() or None,
            drafts=drafts,
        )
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        logger.warning("Unusable Gemini answer: %s", type(error).__name__)
        raise AssistantError(
            502, "The assistant's answer couldn't be read. Please try again."
        ) from error


def _to_draft(item: dict, draft_id: str, tz: ZoneInfo) -> Draft:
    preferred = item.get("preferred_time")
    category = item.get("category")
    return Draft(
        id=draft_id,
        title=str(item["title"]).strip()[:200],
        estimated_minutes=_clamp(item.get("estimated_minutes"), 5, 24 * 60, 30),
        urgency=_clamp(item.get("urgency"), 1, 5, 3),
        difficulty=_clamp(item.get("difficulty"), 1, 5, 3),
        category=category if category in CATEGORIES else "Other",
        fixed_start=_parse_time(item.get("fixed_start"), tz),
        earliest_start=_parse_time(item.get("earliest_start"), tz),
        deadline=_parse_time(item.get("deadline"), tz, end_of_day=True),
        preferred_time=preferred if preferred in PREFERRED_TIMES else None,
        guessed=[name for name in item.get("guessed") or [] if name in GUESSABLE_FIELDS],
    )


def _clamp(value, low: int, high: int, default: int) -> int:
    if value is None:
        return default
    return min(max(int(value), low), high)


def _parse_time(
    value: str | None, tz: ZoneInfo, end_of_day: bool = False
) -> datetime | None:
    """Raises ValueError for an unreadable time: silently dropping a deadline
    would be worse than asking the user to try again."""
    if not value or value == "null":
        return None
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=tz)
    if end_of_day and "T" not in value and " " not in value:
        return datetime.combine(parsed.date(), time(23, 59), tzinfo=tz)
    return parsed
