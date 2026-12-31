"""What happened to a planned session, and what to do about it."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.errors import translated_route
from app.api.v1.endpoints.preferences import get_or_create_preference
from app.api.v1.endpoints.proposals import translate_planning_error
from app.clock import utcnow
from app.core.config import settings
from app.db.base import get_db
from app.schemas.event import EventRead
from app.schemas.proposal import ProposalRead
from app.schemas.session import CheckIn, CheckInResult
from app.services.event_service import to_event_read
from app.services.proposal_service import to_proposal_read
from app.services.session_service import check_in, reschedule_options, start_session

router = APIRouter(
    prefix="/events", tags=["sessions"], route_class=translated_route(translate_planning_error)
)


@router.post("/{event_id}/start", response_model=EventRead)
def start(event_id: int, db: Session = Depends(get_db)):
    now = utcnow()
    event = start_session(db, settings.dev_user_id, event_id, now)
    return to_event_read(event, event.task, now)


@router.post("/{event_id}/check-in", response_model=CheckInResult)
def answer(event_id: int, payload: CheckIn, db: Session = Depends(get_db)):
    """Done, partly done or missed. Send it again to correct an earlier answer."""
    return check_in(db, settings.dev_user_id, event_id, payload, utcnow())


@router.post("/{event_id}/reschedule-options", response_model=ProposalRead, status_code=201)
def choices(event_id: int, db: Session = Depends(get_db)):
    """Suggest other times for this session. Approve one like any proposal."""
    preference = get_or_create_preference(db)
    return to_proposal_read(
        reschedule_options(db, settings.dev_user_id, event_id, preference, utcnow())
    )
