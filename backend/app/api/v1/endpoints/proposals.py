"""Suggested plans: preview, look again, approve or reject."""

from anyio import from_thread
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.errors import translated_route
from app.api.providers import get_route_providers
from app.api.v1.endpoints.preferences import get_or_create_preference
from app.clock import utcnow
from app.core.config import settings
from app.db.base import get_db
from app.schemas.proposal import ProposalApprove, ProposalRead
from app.services.proposal_service import (
    InvalidPlanError,
    NothingToPlanError,
    ProposalConflictError,
    approve_proposal,
    get_proposal,
    preview_plan,
    reject_proposal,
    to_proposal_read,
)
from app.services.session_service import SessionConflictError
from app.services.transport_service import Providers
from app.services.travel_service import estimate_missing, request_exact_routes


def translate_planning_error(error: Exception) -> HTTPException:
    if isinstance(error, NothingToPlanError):
        return HTTPException(status_code=422, detail=str(error))
    if isinstance(error, LookupError):
        return HTTPException(status_code=404, detail=str(error))
    if isinstance(error, (ProposalConflictError, SessionConflictError)):
        return HTTPException(status_code=409, detail=str(error))
    if isinstance(error, InvalidPlanError):
        return HTTPException(status_code=500, detail=str(error))
    return HTTPException(status_code=500, detail="Could not handle the plan")


router = APIRouter(tags=["proposals"], route_class=translated_route(translate_planning_error))


@router.post("/plans/preview", response_model=ProposalRead, status_code=201)
def preview(
    db: Session = Depends(get_db), providers: Providers = Depends(get_route_providers)
):
    """Suggest a plan for all work without a place, moving as little as possible.
    The calendar doesn't change."""
    preference, now = get_or_create_preference(db), utcnow()
    from_thread.run(estimate_missing, db, settings.dev_user_id, preference, providers, now)
    return to_proposal_read(preview_plan(db, settings.dev_user_id, preference, now))


@router.get("/proposals/{proposal_id}", response_model=ProposalRead)
def read(proposal_id: int, db: Session = Depends(get_db)):
    return to_proposal_read(get_proposal(db, settings.dev_user_id, proposal_id))


@router.post("/proposals/{proposal_id}/approve", response_model=ProposalRead)
def approve(
    proposal_id: int,
    payload: ProposalApprove,
    db: Session = Depends(get_db),
    providers: Providers = Depends(get_route_providers),
):
    """Put the chosen option on the calendar."""
    preference = get_or_create_preference(db)
    proposal = approve_proposal(
        db, settings.dev_user_id, proposal_id, payload.option_id, preference, utcnow()
    )
    # The plan is saved at this point, whatever the route service answers.
    from_thread.run(request_exact_routes, db, settings.dev_user_id, providers, utcnow())
    return to_proposal_read(proposal)


@router.post("/proposals/{proposal_id}/reject", response_model=ProposalRead)
def reject(proposal_id: int, db: Session = Depends(get_db)):
    """Turn the suggestion down. The calendar stays as it is."""
    return to_proposal_read(reject_proposal(db, settings.dev_user_id, proposal_id))
