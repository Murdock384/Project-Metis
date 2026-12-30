from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.api.v1.endpoints.events import to_event_read
from app.api.v1.endpoints.preferences import get_or_create_preference
from app.core.config import settings
from app.core.time import local_now
from app.db.base import get_db
from app.schemas.assistant import (
    ConfirmRequest,
    ConfirmResponse,
    PlanRequest,
    PlanResponse,
    PreviewRequest,
    PreviewResponse,
)
from app.services.assistant_service import ConfirmConflict, confirm_drafts, plan_drafts
from app.services.gemini_service import AssistantError, Audio, interpret

router = APIRouter(prefix="/assistant", tags=["assistant"])

# Gemini accepts about 20 MB per request and base64 adds a third.
MAX_AUDIO_BYTES = 10 * 1024 * 1024

# What browsers and phones call their recordings -> what Gemini calls them.
AUDIO_TYPES = {
    "audio/m4a": "audio/m4a",
    "audio/x-m4a": "audio/m4a",
    "audio/mp4": "audio/m4a",
    "audio/webm": "audio/webm",
    "audio/wav": "audio/wav",
    "audio/x-wav": "audio/wav",
    "audio/wave": "audio/wav",
    "audio/mp3": "audio/mp3",
    "audio/mpeg": "audio/mp3",
    "audio/aac": "audio/aac",
    "audio/ogg": "audio/ogg",
    "audio/flac": "audio/flac",
    "audio/aiff": "audio/aiff",
}


def _read_audio(upload: UploadFile) -> Audio:
    # Browsers append the codec, as in "audio/webm;codecs=opus".
    declared = (upload.content_type or "").split(";")[0].strip().lower()
    mime_type = AUDIO_TYPES.get(declared)
    if mime_type is None:
        raise HTTPException(status_code=422, detail="This recording format isn't supported.")
    data = upload.file.read(MAX_AUDIO_BYTES + 1)
    if not data:
        raise HTTPException(status_code=422, detail="The recording is empty.")
    if len(data) > MAX_AUDIO_BYTES:
        raise HTTPException(status_code=413, detail="The recording is too long.")
    return Audio(data=data, mime_type=mime_type)


@router.post("/plan", response_model=PlanResponse)
def plan(
    payload: str = Form(description="A PlanRequest as JSON"),
    audio: UploadFile | None = File(default=None),
    db: Session = Depends(get_db),
):
    """Interpret a typed and/or recorded request and propose times for the
    resulting drafts. Saves nothing."""
    try:
        request = PlanRequest.model_validate_json(payload)
    except ValidationError as error:
        first = error.errors()[0]
        field = ".".join(str(part) for part in first["loc"])
        raise HTTPException(
            status_code=422, detail=f"Invalid request: {field}: {first['msg']}"
        ) from error

    recording = _read_audio(audio) if audio is not None else None
    message = request.message.strip()
    if not message and recording is None:
        raise HTTPException(status_code=422, detail="Type or record a message first.")

    preference = get_or_create_preference(db)
    now = local_now()
    try:
        result = interpret(
            message=message,
            history=request.history,
            drafts=request.drafts,
            audio=recording,
            now=now,
            work_hours=(preference.work_start_hour, preference.work_end_hour),
        )
    except AssistantError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message) from error

    return PlanResponse(
        transcript=result.transcript,
        reply=result.reply,
        question=result.question,
        drafts=plan_drafts(db, settings.dev_user_id, preference, result.drafts, now),
    )


@router.post("/preview", response_model=PreviewResponse)
def preview(payload: PreviewRequest, db: Session = Depends(get_db)):
    """Propose times again after the user edited drafts, without Gemini."""
    preference = get_or_create_preference(db)
    return PreviewResponse(
        drafts=plan_drafts(db, settings.dev_user_id, preference, payload.drafts, local_now())
    )


@router.post("/confirm", response_model=ConfirmResponse, status_code=201)
def confirm(payload: ConfirmRequest, db: Session = Depends(get_db)):
    """Save the drafts at the times shown to the user, all or nothing."""
    try:
        events, pending = confirm_drafts(db, settings.dev_user_id, payload.drafts, local_now())
    except ConfirmConflict as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    return ConfirmResponse(
        events=[to_event_read(event, event.task) for event in events], pending_tasks=pending
    )
