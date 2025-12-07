from pydantic_settings import BaseSettings

class BusinessSettings(BaseSettings):
    cancellation_window_hours: int = 24
    # ... other business settings

