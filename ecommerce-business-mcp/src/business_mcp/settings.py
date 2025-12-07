from pydantic_settings import BaseSettings

class BusinessSettings(BaseSettings):
    cancellation_window_hours: int = 24
    expected_delivery_days: int = 5
    # ... other business settings

