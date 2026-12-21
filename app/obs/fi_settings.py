"""Future AGI settings, read from the environment or .env. Kept apart from app/settings.py (lead-owned).

Tracing and hosted evals are off unless BOTH FI_API_KEY and FI_SECRET_KEY are set."""

from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parent.parent.parent


class FiSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    fi_api_key: str = ""
    fi_secret_key: str = ""
    fi_project_name: str = "gaadidesk"

    @property
    def enabled(self) -> bool:
        return bool(self.fi_api_key.strip() and self.fi_secret_key.strip())
