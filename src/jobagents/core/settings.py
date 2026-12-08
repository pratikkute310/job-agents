"""Runtime settings, read from environment variables (no prefix).

Only real environment variables are read; `jobagents` applies `.env` into the environment
first (see core/envfile.py), so tests never see a developer's `.env`.
"""

from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    database_url: str = "postgresql+psycopg://jobagents:jobagents@localhost:5433/jobagents"
    # Personal config (profile.yaml, companies.csv, resumes/): git-ignored.
    config_dir: Path = Path("config/local")
    # Files the app writes (PDFs, screenshots, browser profile, OAuth tokens): git-ignored.
    data_dir: Path = Path("local_cache")
    # The local embedding model (bge-small) is downloaded here once.
    model_dir: Path = Path(".models")
    telegram_bot_token: SecretStr = SecretStr("")
    telegram_chat_id: str = ""
