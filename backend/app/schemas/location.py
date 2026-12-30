from pydantic import BaseModel, Field, model_validator


class Coordinates(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)


class LocationInput(BaseModel):
    label: str | None = Field(default=None, max_length=200)
    address: str | None = Field(default=None, max_length=500)
    place_id: str | None = Field(default=None, max_length=255)
    coordinates: Coordinates | None = None

    @model_validator(mode="after")
    def require_location_value(self):
        if not any((self.address, self.place_id, self.coordinates)):
            raise ValueError("Provide an address, place_id, or coordinates")
        return self
