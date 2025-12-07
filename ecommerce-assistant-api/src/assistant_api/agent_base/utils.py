from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent.parent.parent


def get_prompts_dir() -> Path:
    """Returns the path to the prompts directory."""
    # Prompts are in assistant_api/prompts/
    return PROJECT_ROOT / "src" / "assistant_api" / "prompts"

