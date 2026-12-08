import json
from datetime import UTC, datetime, timedelta

import boto3
import httpx
import numpy as np
import pytest
import respx

from jobagents.handlers import alerter
from jobagents.integrations import aws, telegram
from jobagents.storage.alertstore import AlertStore

TOKEN = "123:secret-token"
SEND_URL = f"https://api.telegram.org/bot{TOKEN}/sendMessage"
# Quiet hours of zero length, so the time the tests run at never matters.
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


class SameVectorEmbedder:
    """Every text gets the same vector, so every job matches the resume (similarity 1.0)."""

    def __init__(self, model_dir):
        self.model_dir = model_dir

    def embed(self, texts):
        return np.full((len(texts), 4), 0.5, dtype=np.float32)


@pytest.fixture
def env(state_table, tmp_path, monkeypatch):
    """Config in a temp folder, the moto state table, Telegram secrets in moto SSM."""
    (tmp_path / "profile.yaml").write_text(PROFILE, encoding="utf-8")
    (tmp_path / "resumes").mkdir()
    (tmp_path / "resumes" / "backend.txt").write_text("Python backend", encoding="utf-8")
    ssm = boto3.client("ssm")
    ssm.put_parameter(Name="/ja/token", Value=TOKEN, Type="SecureString")
    ssm.put_parameter(Name="/ja/chat", Value="42", Type="SecureString")
    monkeypatch.setenv("JA_CONFIG_URI", str(tmp_path))
    monkeypatch.setenv("JA_STATE_TABLE", "state")
    monkeypatch.setenv("JA_DRY_RUN", "false")
    monkeypatch.setenv("JA_TELEGRAM_TOKEN_PARAM", "/ja/token")
    monkeypatch.setenv("JA_TELEGRAM_CHAT_ID_PARAM", "/ja/chat")
    monkeypatch.setattr(alerter, "FastEmbedder", SameVectorEmbedder)
    alerter._components.cache_clear()
    aws.get_param.cache_clear()
    telegram.telegram_client.cache_clear()
    yield state_table
    alerter._components.cache_clear()
    aws.get_param.cache_clear()
    telegram.telegram_client.cache_clear()


def record(job, message_id="m1"):
    return {"messageId": message_id, "body": job.model_dump_json()}


def metric_lines(text):
    return [json.loads(line) for line in text.splitlines() if line.startswith('{"_aws"')]


@respx.mock
def test_instant_job_is_sent_to_telegram(env, make_job):
    route = respx.post(SEND_URL).mock(return_value=httpx.Response(200, json={}))
    result = alerter.handler({"Records": [record(make_job(title="Backend Engineer"))]}, None)
    assert result == {"batchItemFailures": []}
    assert route.call_count == 1
    body = json.loads(route.calls[0].request.content)
    assert body["chat_id"] == "42"
    assert "<b>Backend Engineer</b>" in body["text"]


@respx.mock
def test_duplicate_record_alerts_once(env, make_job):
    route = respx.post(SEND_URL).mock(return_value=httpx.Response(200, json={}))
    job = make_job()
    result = alerter.handler({"Records": [record(job, "m1"), record(job, "m2")]}, None)
    assert result == {"batchItemFailures": []}
    assert route.call_count == 1


@respx.mock
def test_send_failure_releases_claim_and_reports_failure(env, make_job):
    respx.post(SEND_URL).mock(return_value=httpx.Response(500, json={"ok": False}))
    job = make_job()
    result = alerter.handler({"Records": [record(job, "m1")]}, None)
    assert result == {"batchItemFailures": [{"itemIdentifier": "m1"}]}
    assert AlertStore(env).claim_alert(job.key_hash, datetime.now(UTC)) is True


@respx.mock
def test_one_failed_record_does_not_stop_the_others(env, make_job):
    route = respx.post(SEND_URL).mock(
        side_effect=[httpx.Response(500, json={}), httpx.Response(200, json={})]
    )
    first, second = make_job(external_id="1"), make_job(external_id="2")
    result = alerter.handler({"Records": [record(first, "m1"), record(second, "m2")]}, None)
    assert result == {"batchItemFailures": [{"itemIdentifier": "m1"}]}
    assert route.call_count == 2


@respx.mock
def test_digest_level_job_is_stored_not_sent(env, make_job):
    route = respx.post(SEND_URL)
    job = make_job(title="Data Engineer")  # no title_include word -> digest
    result = alerter.handler({"Records": [record(job)]}, None)
    assert result == {"batchItemFailures": []}
    assert route.call_count == 0
    assert [stored.key for stored, _ in AlertStore(env).pop_digest()] == [job.key]


@respx.mock
def test_redelivered_digest_job_is_stored_once(env, make_job):
    job = make_job(title="Data Engineer")
    alerter.handler({"Records": [record(job, "m1"), record(job, "m2")]}, None)
    assert len(AlertStore(env).pop_digest()) == 1


@respx.mock
def test_dropped_job_is_neither_sent_nor_stored(env, make_job):
    route = respx.post(SEND_URL)
    result = alerter.handler({"Records": [record(make_job(title="Backend Intern"))]}, None)
    assert result == {"batchItemFailures": []}
    assert route.call_count == 0
    assert AlertStore(env).pop_digest() == []


@respx.mock
def test_instant_alert_emits_delay_metrics(env, make_job, capsys):
    respx.post(SEND_URL).mock(return_value=httpx.Response(200, json={}))
    now = datetime.now(UTC)
    job = make_job(first_seen_at=now - timedelta(seconds=30), posted_at=now - timedelta(minutes=5))
    alerter.handler({"Records": [record(job)]}, None)
    lines = {
        name: line[name]
        for line in metric_lines(capsys.readouterr().out)
        for name in line
        if name.endswith("DelaySeconds")
    }
    assert 30 <= lines["PipelineDelaySeconds"] < 60
    assert lines["DetectionDelaySeconds"] == pytest.approx(270)


@respx.mock
def test_workday_jobs_have_no_detection_delay_metric(env, make_job, capsys):
    respx.post(SEND_URL).mock(return_value=httpx.Response(200, json={}))
    now = datetime.now(UTC)
    job = make_job(source="workday", first_seen_at=now, posted_at=now - timedelta(days=1))
    alerter.handler({"Records": [record(job)]}, None)
    names = {name for line in metric_lines(capsys.readouterr().out) for name in line}
    assert "PipelineDelaySeconds" in names
    assert "DetectionDelaySeconds" not in names


@respx.mock
def test_dry_run_needs_no_telegram_secrets(env, make_job, monkeypatch):
    monkeypatch.setenv("JA_DRY_RUN", "true")
    monkeypatch.setenv("JA_TELEGRAM_TOKEN_PARAM", "/missing")
    route = respx.post(SEND_URL)
    result = alerter.handler({"Records": [record(make_job())]}, None)
    assert result == {"batchItemFailures": []}
    assert route.call_count == 0
