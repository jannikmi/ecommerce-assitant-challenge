"""Test package for ecommerce-assistant-api.

This module loads environment variables from the project root .env file
using the environs library, making them available to all tests.
"""

from pathlib import Path
from environs import Env

# Get the project root directory (two levels up from this file)
# This file is at: ecommerce-assistant-api/tests/__init__.py
# Project root is at: ecommerce-assitant-challenge/
_current_file = Path(__file__).resolve()
_tests_dir = _current_file.parent
_api_dir = _tests_dir.parent
_project_root = _api_dir.parent

# Load .env file from project root
env = Env()
_env_file = _project_root / ".env"
if _env_file.exists():
    env.read_env(_env_file)
else:
    # If .env doesn't exist, environs will use environment variables
    # This is fine for CI/CD environments
    pass

