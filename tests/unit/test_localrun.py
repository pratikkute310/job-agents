from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from jobagents.localrun import next_digest_time, read_env_file


def test_read_env_file_skips_comments_and_trims_values(tmp_path):
    env = tmp_path / ".env"
    env.write_text(
        "﻿# a comment\n\nJA_ENV=local\nTELEGRAM_BOT_TOKEN= 123:abc \n"
        'TELEGRAM_CHAT_ID="42"\nURL=https://x.test/?a=1&b=2\nnot a setting\n',
        encoding="utf-8",
    )
    assert read_env_file(env) == {
        "JA_ENV": "local",
        "TELEGRAM_BOT_TOKEN": "123:abc",
        "TELEGRAM_CHAT_ID": "42",
        "URL": "https://x.test/?a=1&b=2",
    }


def test_missing_env_file_is_empty(tmp_path):
    assert read_env_file(tmp_path / "missing.env") == {}


def ist(hour, minute, day=8):
    return datetime(2026, 12, day, hour, minute, tzinfo=ZoneInfo("Asia/Kolkata")).astimezone(UTC)


def test_next_digest_is_the_morning_one_before_7_30():
    assert next_digest_time(ist(6, 0), "Asia/Kolkata") == ist(7, 30)


def test_next_digest_is_strictly_after_now():
    assert next_digest_time(ist(7, 30), "Asia/Kolkata") == ist(19, 0)


def test_next_digest_after_the_evening_one_is_tomorrow_morning():
    assert next_digest_time(ist(20, 0), "Asia/Kolkata") == ist(7, 30, day=9)
    assert next_digest_time(ist(20, 0), "Asia/Kolkata").tzinfo == UTC
