"""Transport preview, persistence, and dynamic refresh endpoints."""

from collections.abc import Callable

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from sqlalchemy.orm import Session

from app.clock import utcnow
from app.core.config import settings
from app.db.base import get_db
from app.schemas.transport_models import (
    ProviderAvailability,
    RoutePlan,
    TransportEventRequest,
    TransportEventResponse,
    TransportProvider,
    TransportRefreshRequest,
    TransportRefreshResponse,
)
from app.services.event_service import to_event_read
from app.services.routing import GoogleRoutesProvider, JakdojadeRouteProvider
from app.services.routing.base import (
    ProviderConfigurationError,
    ProviderNotImplementedError,
    RouteProviderError,
)
from app.services.transport_service import (
    Providers,
    TransportConflictError,
    create_transport_event,
    get_transport_event,
    preview_transport,
    refresh_transport_event,
)


def _translate_error(error: Exception) -> HTTPException:
    if isinstance(error, ValueError):
        return HTTPException(status_code=422, detail=str(error))
    if isinstance(error, LookupError):
        return HTTPException(status_code=404, detail=str(error))
    if isinstance(error, TransportConflictError):
        return HTTPException(status_code=409, detail=str(error))
    if isinstance(error, ProviderNotImplementedError):
        return HTTPException(status_code=501, detail=str(error))
    if isinstance(error, ProviderConfigurationError):
        return HTTPException(status_code=503, detail=str(error))
    if isinstance(error, RouteProviderError):
        return HTTPException(status_code=502, detail=str(error))
    return HTTPException(status_code=500, detail="Could not plan transport")


class _TranslatedErrorRoute(APIRoute):
    """Applies the translator above to every handler on this router."""

    def get_route_handler(self) -> Callable:
        handle = super().get_route_handler()

        async def translated(request: Request) -> Response:
            try:
                return await handle(request)
            except (HTTPException, RequestValidationError):
                raise
            except Exception as error:
                raise _translate_error(error) from error

        return translated


router = APIRouter(
    prefix="/transport-events", tags=["transport-events"], route_class=_TranslatedErrorRoute
)


def get_route_providers() -> Providers:
    return {
        TransportProvider.GOOGLE: GoogleRoutesProvider(
            api_key=settings.google_maps_api_key,
            base_url=settings.google_routes_base_url,
            timeout_seconds=settings.google_routes_timeout_seconds,
        ),
        TransportProvider.JAKDOJADE: JakdojadeRouteProvider(),
    }


@router.get("/providers", response_model=list[ProviderAvailability])
def list_providers():
    return [
        ProviderAvailability(
            id=TransportProvider.GOOGLE, available=bool(settings.google_maps_api_key)
        ),
        ProviderAvailability(
            id=TransportProvider.JAKDOJADE,
            available=False,
            reason="Not implemented",
        ),
    ]


@router.post("/preview", response_model=RoutePlan)
async def preview(
    payload: TransportEventRequest,
    db: Session = Depends(get_db),
    providers: Providers = Depends(get_route_providers),
):
    return await preview_transport(db, settings.dev_user_id, payload, providers)


@router.post("", response_model=TransportEventResponse, status_code=201)
async def create(
    payload: TransportEventRequest,
    db: Session = Depends(get_db),
    providers: Providers = Depends(get_route_providers),
):
    event, plan = await create_transport_event(db, settings.dev_user_id, payload, providers)
    return TransportEventResponse(scheduled_event=to_event_read(event), route_plan=plan)


@router.get("/{event_id}", response_model=TransportEventResponse)
def read(event_id: int, db: Session = Depends(get_db)):
    event, plan = get_transport_event(db, settings.dev_user_id, event_id)
    return TransportEventResponse(scheduled_event=to_event_read(event), route_plan=plan)


@router.post("/{event_id}/refresh", response_model=TransportRefreshResponse)
async def refresh(
    event_id: int,
    payload: TransportRefreshRequest,
    db: Session = Depends(get_db),
    providers: Providers = Depends(get_route_providers),
):
    event, previous, plan = await refresh_transport_event(
        db,
        settings.dev_user_id,
        event_id,
        providers,
        reason=payload.reason,
        current_location=payload.current_location,
        now=payload.observed_at or utcnow(),
    )
    return TransportRefreshResponse(
        scheduled_event=to_event_read(event),
        previous_plan_id=previous.plan_id,
        route_plan=plan,
        event_changed=(
            event.start_time != previous.safe_leave_time
            or event.end_time != previous.estimated_arrival_time
        ),
        old_safe_leave_time=previous.safe_leave_time,
        new_safe_leave_time=plan.safe_leave_time,
    )
