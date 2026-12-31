"""Builds the route providers from the settings, for endpoints that need them."""

from app.core.config import settings
from app.schemas.transport_models import TransportProvider
from app.services.routing import GoogleRoutesProvider
from app.services.transport_service import Providers


def get_route_providers() -> Providers:
    return {
        TransportProvider.GOOGLE: GoogleRoutesProvider(
            api_key=settings.google_maps_api_key,
            base_url=settings.google_routes_base_url,
            timeout_seconds=settings.google_routes_timeout_seconds,
        ),
    }
