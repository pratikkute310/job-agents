from pathlib import Path

import pytest

from jobagents.core.settings import Settings


def test_settings_read_unprefixed_env(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "t0ken")
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://x")
    s = Settings()
    assert s.telegram_bot_token.get_secret_value() == "t0ken"
    assert s.database_url.endswith("//x")
    assert "t0ken" not in repr(s)  # the token never shows in logs


def test_settings_defaults(monkeypatch: pytest.MonkeyPatch):
    for name in ("DATABASE_URL", "CONFIG_DIR", "TELEGRAM_CHAT_ID"):
        monkeypatch.delenv(name, raising=False)
    s = Settings()
    assert s.database_url == "postgresql+psycopg://jobagents:jobagents@localhost:5433/jobagents"
    assert s.config_dir == Path("config/local")
    assert s.telegram_chat_id == ""
