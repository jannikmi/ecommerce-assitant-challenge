from pydantic_settings import BaseSettings

class LLMSettings(BaseSettings):
    openai_model: str = "gpt-4o"
    openai_temperature: float = 0.0
    reasoning_effort: str = "medium"

