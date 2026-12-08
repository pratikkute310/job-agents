import os

import pytest

from jobagents.core.envfile import apply_env_file, load_env_file


def test_env_file_strips_quotes_spaces_and_bom(tmp_path):
    p = tmp_path / ".env"
    p.write_bytes('﻿# c\nTELEGRAM_BOT_TOKEN = " 12:ab "\nEMPTY=\nnot a line\n'.encode())
    assert load_env_file(p) == {"TELEGRAM_BOT_TOKEN": "12:ab", "EMPTY": ""}


def test_env_file_never_overrides_the_real_environment(tmp_path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "real")
    monkeypatch.delenv("JA_TEST_ONLY_KEY", raising=False)
    (tmp_path / ".env").write_text("TELEGRAM_CHAT_ID=file\nJA_TEST_ONLY_KEY=from-file\n")
    apply_env_file(tmp_path / ".env")
    assert os.environ["TELEGRAM_CHAT_ID"] == "real"
    assert os.environ["JA_TEST_ONLY_KEY"] == "from-file"
    monkeypatch.delenv("JA_TEST_ONLY_KEY")


def test_missing_env_file_is_fine(tmp_path):
    assert load_env_file(tmp_path / "none") == {}


def test_an_empty_value_leaves_the_variable_unset(tmp_path, monkeypatch: pytest.MonkeyPatch):
    # An empty ANTHROPIC_API_KEY= must not hide the `ant auth login` sign-in.
    monkeypatch.delenv("JA_TEST_EMPTY", raising=False)
    env = tmp_path / ".env"
    env.write_text("JA_TEST_EMPTY=\n", encoding="utf-8")
    apply_env_file(env)
    assert "JA_TEST_EMPTY" not in os.environ
