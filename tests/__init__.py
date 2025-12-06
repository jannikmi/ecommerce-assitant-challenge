"""Test package initialization - loads environment variables from .env file."""

from pathlib import Path
from environs import Env

# Get the project root directory (parent of tests directory)
project_root = Path(__file__).parent.parent

# Initialize environs and load .env file from project root
env = Env()
env.read_env(path=project_root / ".env")  # Load .env file to make OPENAI_API_KEY and other env vars available

