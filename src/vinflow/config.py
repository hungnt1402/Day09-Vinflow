"""Configuration for VinFlow application."""

import os
from pathlib import Path

# Hardcoded model name per competition and grading requirements
MODEL_NAME: str = "gpt-4o-mini"

# Root paths
PROJECT_ROOT: Path = Path(__file__).resolve().parent.parent.parent
DATA_DIR: Path = PROJECT_ROOT / "data"
INPUT_DIR: Path = PROJECT_ROOT / "input"
OUTPUT_DIR: Path = PROJECT_ROOT / "output"
LOGGING_DIR: Path = PROJECT_ROOT / "logging"

# Credentials (from environment only)
OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "")
