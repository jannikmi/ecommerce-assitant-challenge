from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent.parent


def get_prompts_dir() -> Path:
    """Returns the path to the prompts directory."""
    # Assuming this is called from src/agent_base/utils.py
    # and prompts are in src/prompts/
    return PROJECT_ROOT / "src" / "prompts"

