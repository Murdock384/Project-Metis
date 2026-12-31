"""Tools for trying things out by hand. Only available with DEV_TOOLS=true."""

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import AwareDatetime, BaseModel
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.api.v1.endpoints.preferences import get_or_create_preference
from app.clock import travel_to, utcnow
from app.core.config import settings
from app.db.base import get_db
from app.models.user_preference import UserPreference
from app.services.dev_service import seed_scenario

router = APIRouter(prefix="/dev", tags=["dev tools"])


class DevClock(BaseModel):
    # Leave empty to go back to the real time.
    now: AwareDatetime | None = None


class DevTime(BaseModel):
    now: datetime


@router.post("/clock", response_model=DevTime)
def set_clock(payload: DevClock):
    """Pretend it is another moment. Time runs on from there."""
    travel_to(payload.now)
    return DevTime(now=utcnow())


@router.post("/seed/{scenario}", response_model=DevTime)
def seed(scenario: str, db: Session = Depends(get_db)):
    """Replace ALL your tasks and events with a sample week, and move the clock
    to it. Try `missed_session` or `my_week`."""
    if not settings.database_url.startswith("sqlite"):
        raise HTTPException(status_code=403, detail="Only allowed on a local SQLite database")
    db.execute(delete(UserPreference).where(UserPreference.user_id == settings.dev_user_id))
    preference = get_or_create_preference(db)
    try:
        now = seed_scenario(db, settings.dev_user_id, scenario, preference)
    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail="No such scenario") from error
    travel_to(now)
    return DevTime(now=utcnow())
