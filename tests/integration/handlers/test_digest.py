import json
from datetime import UTC, datetime

import boto3
import httpx
import pytest
import respx

from jobagents.domain.models import AlertDecision
from jobagents.handlers import digest
from jobagents.integrations import aws, telegram
from jobagents.integrations.telegram import TelegramError
from jobagents.storage.alertstore import AlertStore

TOKEN = "123:secret-token"
SEND_URL = f"https://api.telegram.org/bot{TOKEN}/sendMessage"
NOW = datetime(2026, 12, 8, 2, 0, tzinfo=UTC)


@pytest.fixture
def env(state_table, monkeypatch):
    ssm = boto3.client("ssm")
    ssm.put_parameter(Name="/ja/token", Value=TOKEN, Type="SecureString")
    ssm.put_parameter(Name="/ja/chat", Value="42", Type="SecureString")
    monkeypatch.setenv("JA_STATE_TABLE", "state")
    monkeypatch.setenv("JA_DRY_RUN", "false")
    monkeypatch.setenv("JA_TELEGRAM_TOKEN_PARAM", "/ja/token")
    monkeypatch.setenv("JA_TELEGRAM_CHAT_ID_PARAM", "/ja/chat")
    aws.get_param.cache_clear()
    telegram.telegram_client.cache_clear()
    yield AlertStore(state_table)
    aws.get_param.cache_clear()
    telegram.telegram_client.cache_clear()


def add_items(store, make_job, n):
    for i in range(n):
        job = make_job(external_id=str(i), title=f"Engineer {i}", url=f"https://example.com/{i}")
        decision = AlertDecision(
            level="digest", reason="good match", similarity=0.7, best_resume="java"
        )
        store.add_digest(job, decision, NOW)


@respx.mock
def test_digest_empty_sends_nothing(env):
    route = respx.post(SEND_URL)
    assert digest.handler({}, None) == {"sent": 0}
    assert route.call_count == 0


@respx.mock
def test_digest_sends_one_message(env, make_job):
    route = respx.post(SEND_URL).mock(return_value=httpx.Response(200, json={}))
    add_items(env, make_job, 3)
    assert digest.handler({}, None) == {"sent": 3}
    assert route.call_count == 1
    text = json.loads(route.calls[0].request.content)["text"]
    assert text.count("• <a href=") == 3
    assert env.pop_digest() == []


@respx.mock
def test_digest_send_failure_keeps_the_jobs_for_next_time(env, make_job):
    respx.post(SEND_URL).mock(return_value=httpx.Response(500, json={}))
    add_items(env, make_job, 3)
    with pytest.raises(TelegramError):
        digest.handler({}, None)
    assert sorted(job.external_id for job, _ in env.pop_digest()) == ["0", "1", "2"]
