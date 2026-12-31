"""Turns domain errors into HTTP responses for a whole router at once."""

from collections.abc import Callable

from fastapi import HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute


def translated_route(translate: Callable[[Exception], HTTPException]) -> type[APIRoute]:
    """A route class that applies `translate` to every handler."""

    class TranslatedErrorRoute(APIRoute):
        def get_route_handler(self) -> Callable:
            handle = super().get_route_handler()

            async def translated(request: Request) -> Response:
                try:
                    return await handle(request)
                except (HTTPException, RequestValidationError):
                    raise
                except Exception as error:
                    raise translate(error) from error

            return translated

    return TranslatedErrorRoute
