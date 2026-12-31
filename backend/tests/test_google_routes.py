"""Reading a real Google Routes reply, shortened."""

import asyncio
from datetime import UTC, datetime

from app.schemas.location import LocationInput
from app.schemas.transport_models import TravelMode
from app.services.routing import google_routes
from app.services.routing.base import RouteCalculationRequest

REPLY = {
    "routes": [
        {
            "distanceMeters": 4833,
            "duration": "1945s",
            "legs": [
                {
                    "steps": [
                        {"travelMode": "WALK", "staticDuration": "204s", "distanceMeters": 253},
                        {
                            "travelMode": "TRANSIT",
                            "staticDuration": "780s",
                            "distanceMeters": 3474,
                            "transitDetails": {
                                "stopDetails": {
                                    "departureStop": {"name": "Świdnicka"},
                                    "departureTime": "2027-01-04T12:04:00Z",
                                    "arrivalStop": {"name": "Niedźwiedzia"},
                                    "arrivalTime": "2027-01-04T12:17:00Z",
                                },
                                "headsign": "Leśnica",
                                "transitLine": {"nameShort": "10", "vehicle": {"type": "TRAM"}},
                            },
                        },
                        {"travelMode": "WALK", "staticDuration": "916s", "distanceMeters": 1106},
                    ]
                }
            ],
        }
    ]
}


def test_a_real_reply_becomes_a_route(monkeypatch):
    sent = {}

    def reply(url, body, headers, timeout):
        sent.update(body=body, headers=headers)
        return REPLY

    monkeypatch.setattr(google_routes, "_post_json", reply)
    provider = google_routes.GoogleRoutesProvider("key", "https://example.test", 5)
    request = RouteCalculationRequest(
        origin=LocationInput(address="Rynek 1"),
        destination=LocationInput(address="Legnicka 58"),
        travel_mode=TravelMode.TRANSIT,
        requested_arrival_time=datetime(2027, 1, 4, 12, 40, tzinfo=UTC),
        routing_arrival_time=datetime(2027, 1, 4, 12, 35, tzinfo=UTC),
        safety_buffer_minutes=10,
    )
    (plan,) = asyncio.run(provider.calculate_route(request))

    # Leaves in time to walk to the stop.
    assert plan.route_departure_time == datetime(2027, 1, 4, 12, 0, 36, tzinfo=UTC)
    assert plan.safe_leave_time == datetime(2027, 1, 4, 11, 50, 36, tzinfo=UTC)
    assert [step.duration_minutes for step in plan.steps] == [4, 13, 16]
    assert plan.summary == "Take 10"
    # A single unknown field makes Google refuse the request.
    fields = sent["headers"]["X-Goog-FieldMask"].split(",")
    assert "routes.legs.steps.staticDuration" in fields
    assert "routes.legs.steps.duration" not in fields
