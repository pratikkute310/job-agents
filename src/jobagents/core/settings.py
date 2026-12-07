"""Runtime settings, read from `JA_*` environment variables.

Only environment variables are read (no automatic `.env` loading), so Lambda and
tests behave the same. For local runs: `uv run --env-file .env ...`.
"""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="JA_")

    env: str = ""
    state_table: str = ""
    scan_queue_url: str = ""
    newjobs_queue_url: str = ""
    config_uri: str = ""
    # Names of SSM Parameter Store entries; the secret values never live in env vars.
    telegram_token_param: str = ""
    telegram_chat_id_param: str = ""
    telegram_secret_param: str = ""
    # True = log what would be sent instead of sending it.
    dry_run: bool = True
    model_dir: str = "/opt/models"
