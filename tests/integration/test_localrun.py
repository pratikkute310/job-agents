import json
import os

import httpx
import numpy as np
import pytest
import respx
from moto import mock_aws

from jobagents import localrun
from jobagents.domain.models import RawJob
from jobagents.handlers import alerter, scanner
from jobagents.ingestion import connectors
from jobagents.integrations import aws, telegram
from jobagents.integrations.aws import dynamo_table
from jobagents.storage.alertstore import AlertStore

TOKEN = "123:secret-token"
API = f"https://api.telegram.org/bot{TOKEN}"
SECRET = "local-secret"
PROFILE = """\
title_include: [backend]
title_exclude: [intern]
my_years: 3
instant_min_similarity: 0.6
digest_min_similarity: 0.3
quiet_start: "00:00"
quiet_end: "00:00"
resumes: {backend: resumes/backend.txt}
"""
COMPANIES = "id,name,ats,board,cities,tier,search\nacme,Acme,greenhouse,acme,pune,watchlist,\n"


def raw(n, title="Backend Engineer"):
    return RawJob(
        external_id=f"p{n}",
        title=f"{title} {n}",
        location_text="Pune, India",
        url=f"https://example.com/{n}",
        posted_at=None,
        description="Node.js",
    )


class FakeConnector:
    def __init__(self):
        self.jobs = [raw(0)]

    async def fetch(self, company, client):
        return self.jobs


class SameVectorEmbedder:
    def __init__(self, model_dir):
        pass

    def embed(self, texts):
        return np.full((len(texts), 4), 0.5, dtype=np.float32)


def clear_caches():
    scanner._load_config.cache_clear()
    alerter._components.cache_clear()
    telegram.telegram_client.cache_clear()
    aws.get_param.cache_clear()


@pytest.fixture
def local(tmp_path, monkeypatch):
    """Your config in a temp folder, a fake job site and a fake embedding model."""
    for name in localrun.MANAGED_ENV:
        # Same value, but now monkeypatch restores it after the test, whatever main() sets.
        monkeypatch.setenv(name, os.environ.get(name, ""))
    config = tmp_path / "config"
    (config / "resumes").mkdir(parents=True)
    (config / "profile.yaml").write_text(PROFILE, encoding="utf-8")
    (config / "companies.csv").write_text(COMPANIES, encoding="utf-8")
    (config / "resumes" / "backend.txt").write_text("Node.js backend", encoding="utf-8")
    monkeypatch.setenv("JA_CONFIG_URI", str(config))
    monkeypatch.setenv("JA_DRY_RUN", "false")
    fake = FakeConnector()
    monkeypatch.setitem(connectors._CONNECTORS, "greenhouse", fake)
    monkeypatch.setattr(alerter, "FastEmbedder", SameVectorEmbedder)
    clear_caches()
    yield {"config": config, "fake": fake, "tmp": tmp_path}
    clear_caches()


@pytest.fixture
def runner(local):
    """A runner on fake AWS that sends to (mocked) Telegram."""
    with mock_aws():
        localrun.create_fake_aws(TOKEN, "42", SECRET)
        client = telegram.telegram_client(False, localrun.TOKEN_PARAM, localrun.CHAT_ID_PARAM)
        yield localrun.LocalRunner(client, SECRET, local["tmp"] / "state.json")


def texts(route):
    return [json.loads(call.request.content)["text"] for call in route.calls]


@respx.mock
def test_first_scan_is_silent_then_a_new_job_is_alerted(runner, local):
    route = respx.post(f"{API}/sendMessage").mock(return_value=httpx.Response(200, json={}))
    runner.scan("watchlist")
    assert route.call_count == 0  # the first scan only remembers what is already listed

    local["fake"].jobs.append(raw(1))
    runner.scan("watchlist")
    assert len(texts(route)) == 1
    assert "Backend Engineer 1" in texts(route)[0]


@respx.mock
def test_digest_job_waits_for_the_digest(runner, local):
    route = respx.post(f"{API}/sendMessage").mock(return_value=httpx.Response(200, json={}))
    runner.scan("watchlist")
    local["fake"].jobs.append(raw(1, title="Data Engineer"))  # no title_include word
    runner.scan("watchlist")
    assert route.call_count == 0

    assert runner.send_digest() == 1
    assert "Data Engineer 1" in texts(route)[0]


@respx.mock
def test_button_tap_is_handled_answered_and_confirmed(runner):
    tap = {
        "update_id": 7,
        "callback_query": {"id": "cb1", "data": "watch:acme", "message": {"chat": {"id": 42}}},
    }
    updates = respx.post(f"{API}/getUpdates").mock(
        side_effect=[
            httpx.Response(200, json={"ok": True, "result": [tap]}),
            httpx.Response(200, json={"ok": True, "result": []}),
        ]
    )
    answer = respx.post(f"{API}/answerCallbackQuery").mock(
        return_value=httpx.Response(200, json={})
    )

    assert runner.handle_taps(timeout=0) == 1
    assert runner.handle_taps(timeout=0) == 0

    assert AlertStore(dynamo_table(localrun.STATE_TABLE)).watch_overrides() == {"acme"}
    assert answer.call_count == 1
    assert json.loads(updates.calls[1].request.content)["offset"] == 8  # tap 7 is not seen twice


@respx.mock
def test_state_survives_a_restart(local):
    route = respx.post(f"{API}/sendMessage").mock(return_value=httpx.Response(200, json={}))
    state = local["tmp"] / "state.json"
    with mock_aws():
        localrun.create_fake_aws(TOKEN, "42", SECRET)
        first = localrun.LocalRunner(None, SECRET, state)
        first.scan("watchlist")  # baseline
        assert first.save_state() > 0
    clear_caches()

    local["fake"].jobs.append(raw(1))  # posted while the laptop was off
    with mock_aws():
        localrun.create_fake_aws(TOKEN, "42", SECRET)
        client = telegram.telegram_client(False, localrun.TOKEN_PARAM, localrun.CHAT_ID_PARAM)
        second = localrun.LocalRunner(client, SECRET, state)
        assert second.load_state() > 0
        second.scan("watchlist")
    assert ["Backend Engineer 1" in text for text in texts(route)] == [True]


def write_env(local, token=TOKEN, chat="42"):
    env = local["tmp"] / ".env"
    env.write_text(f"TELEGRAM_BOT_TOKEN={token}\nTELEGRAM_CHAT_ID={chat}\n", encoding="utf-8")
    return env


def main_args(local, env, *extra):
    return [
        "--config",
        str(local["config"]),
        "--env-file",
        str(env),
        "--state-file",
        str(local["tmp"] / "state.json"),
        *extra,
    ]


@respx.mock
def test_main_once_sends_new_jobs_to_telegram(local):
    route = respx.post(f"{API}/sendMessage").mock(return_value=httpx.Response(200, json={}))
    env = write_env(local)
    assert localrun.main(main_args(local, env, "--once")) == 0  # baseline, saved to the state file
    clear_caches()
    local["fake"].jobs.append(raw(1))

    assert localrun.main(main_args(local, env, "--once")) == 0

    assert len(texts(route)) == 1 and "Backend Engineer 1" in texts(route)[0]


@respx.mock
def test_main_without_telegram_details_prints_instead(local, caplog):
    caplog.set_level("INFO")
    route = respx.post(f"{API}/sendMessage")
    env = write_env(local, token="", chat="")
    localrun.main(main_args(local, env, "--once"))
    clear_caches()
    local["fake"].jobs.append(raw(1))

    localrun.main(main_args(local, env, "--once"))

    assert route.call_count == 0
    assert "TELEGRAM_BOT_TOKEN" in caplog.text  # tells you what is missing
    assert "dry run, not sent" in caplog.text and "Backend Engineer 1" in caplog.text


@respx.mock
def test_main_test_alert_sends_one_sample_alert(local):
    route = respx.post(f"{API}/sendMessage").mock(return_value=httpx.Response(200, json={}))
    assert localrun.main(main_args(local, write_env(local), "--test-alert")) == 0
    assert len(texts(route)) == 1
    assert "Test alert" in texts(route)[0]
    assert "reply_markup" in json.loads(route.calls[0].request.content)
