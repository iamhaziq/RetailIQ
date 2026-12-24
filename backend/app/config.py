"""Settings, read from the environment and from the .env file in the project root."""

import os
from pathlib import Path

ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


def _from_file() -> dict[str, str]:
    values = {}
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text().splitlines():
            line = line.strip().removeprefix("export ")
            if line and not line.startswith("#") and "=" in line:
                name, value = line.split("=", 1)
                values[name.strip()] = value.strip().strip("\"'")
    return values


def get(*names: str, default: str = "") -> str:
    """The first of `names` that is set."""
    saved = _from_file()
    for name in names:
        value = os.getenv(name) or saved.get(name)
        if value:
            return value
    return default
