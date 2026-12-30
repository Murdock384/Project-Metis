from datetime import datetime
from typing import Protocol, Self

from pydantic import BaseModel, ConfigDict, model_validator

from app.schemas.transport_models import (
    LocationInput,
    RoutePlan,
    TransportProvider,
    TravelMode,
)


class RouteProviderError(Exception):
    """A provider failed to return a usable route."""


class ProviderConfigurationError(RouteProviderError):
    """The provider is enabled in code but lacks required configuration."""


class ProviderNotImplementedError(RouteProviderError):
    """A known provider has deliberately not been integrated yet."""


class RouteCalculationRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    origin: LocationInput
    destination: LocationInput
    travel_mode: TravelMode
    requested_arrival_time: datetime
    routing_arrival_time: datetime | None = None
    departure_time: datetime | None = None
    safety_buffer_minutes: int = 0
    compute_alternatives: bool = True
    revision: int = 1

    @model_validator(mode="after")
    def check_one_time_is_set(self) -> Self:
        if (self.routing_arrival_time is None) == (self.departure_time is None):
            raise ValueError("Set exactly one of routing_arrival_time or departure_time")
        return self


class RouteProvider(Protocol):
    provider: TransportProvider

    async def calculate_route(self, request: RouteCalculationRequest) -> list[RoutePlan]:
        ...
