from pydantic_settings import BaseSettings

class LLMSettings(BaseSettings):
    openai_model: str = "gpt-4o-mini"
    openai_temperature: float = 0.2
    reasoning_effort: str = "low"

