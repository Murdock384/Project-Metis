from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # .env can hold keys for parts that aren't built yet. Errors must not show
    # values, because some of them are secret.
    model_config = SettingsConfigDict(
        env_file=".env", extra="ignore", hide_input_in_errors=True
    )

    database_url: str = "sqlite:///./metis.db"
    dev_user_id: int = 1
    dev_user_name: str = "Dev User"

    # Seed values for a user's first UserPreference row; the solver reads the
    # per-user record, not these.
    work_start_hour: int = 8
    work_end_hour: int = 22
    horizon_days: int = 7
    slot_minutes: int = 15
    peak_focus_start_hour: int = 9
    peak_focus_end_hour: int = 12
    min_break_minutes: int = 0
    max_daily_task_minutes: int = 5 * 60

    # Sample weeks and a movable clock, for trying things out by hand.
    dev_tools: bool = False

    cors_origins: list[str] = ["*"]

    # Routes API credentials stay on the backend.  The mobile/web client only
    # calls our transport endpoints and never receives this key.
    google_maps_api_key: str | None = None
    google_routes_base_url: str = "https://routes.googleapis.com/directions/v2:computeRoutes"
    google_routes_timeout_seconds: float = 10.0
    user_timezone: str = "Europe/Warsaw"

    # The Gemini key also stays on the backend; the app only talks to /assistant.
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_timeout_seconds: float = 45.0


settings = Settings()
