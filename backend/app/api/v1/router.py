from fastapi import APIRouter

from app.api.v1.endpoints import (
    assistant,
    events,
    preferences,
    proposals,
    sessions,
    tasks,
    transport_events,
)
from app.core.config import settings

api_router = APIRouter()
api_router.include_router(tasks.router)
api_router.include_router(events.router)
api_router.include_router(sessions.router)
api_router.include_router(preferences.router)
api_router.include_router(proposals.router)
api_router.include_router(transport_events.router)
api_router.include_router(assistant.router)

if settings.dev_tools:
    # Imported only here: it reads the sample weeks, which a real deployment
    # doesn't need.
    from app.api.v1.endpoints import dev

    api_router.include_router(dev.router)
