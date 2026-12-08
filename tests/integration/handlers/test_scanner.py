import json
import logging

import boto3
import pytest

from jobagents.domain.models import Job, RawJob
from jobagents.handlers import scanner as scanner_handler
from jobagents.ingestion import connectors

PROFILE = """\
target_cities: [pune, bangalore, hyderabad]
title_include: [backend]
title_exclude: [intern]
my_years: 3
resumes: {}
"""
COMPANIES = "id,name,ats,board,cities,tier,search\nacme,Acme,greenhouse,acme,pune,watchlist,\n"


def raw(n: int) -> RawJob:
    return RawJob(
        external_id=f"p{n}",
        title=f"Backend Engineer {n}",
        location_text="Pune, India",
        url=f"https://example.com/{n}",
        posted_at=None,
        description="Node.js",
    )


class FakeConnector:
    def __init__(self):
        self.jobs: list[RawJob] = []

    async def fetch(self, company, client):
        return self.jobs


class SpySqs:
    """Passes calls to the real (moto) client and records each send_message_batch size."""

    def __init__(self, real, fail=False):
        self.real, self.fail, self.batch_sizes = real, fail, []

    def send_message_batch(self, QueueUrl, Entries):
        self.batch_sizes.append(len(Entries))
        if self.fail:
            return {"Successful": [], "Failed": [{"Id": e["Id"], "Code": "x"} for e in Entries]}
        return self.real.send_message_batch(QueueUrl=QueueUrl, Entries=Entries)


@pytest.fixture
def env(state_table, tmp_path, monkeypatch):
    """Config in a temp folder, the moto state table and an empty new-jobs queue."""
    (tmp_path / "profile.yaml").write_text(PROFILE, encoding="utf-8")
    (tmp_path / "companies.csv").write_text(COMPANIES, encoding="utf-8")
    queue_url = boto3.client("sqs").create_queue(QueueName="newjobs")["QueueUrl"]
    monkeypatch.setenv("JA_CONFIG_URI", str(tmp_path))
    monkeypatch.setenv("JA_STATE_TABLE", "state")
    monkeypatch.setenv("JA_NEWJOBS_QUEUE_URL", queue_url)
    fake = FakeConnector()
    monkeypatch.setitem(connectors._CONNECTORS, "greenhouse", fake)
    spy = SpySqs(boto3.client("sqs"))
    monkeypatch.setattr(scanner_handler, "sqs_client", lambda: spy)
    return {"queue_url": queue_url, "fake": fake, "spy": spy}


def event(*company_ids: str) -> dict:
    body = json.dumps({"company_ids": list(company_ids), "tier": "watchlist"})
    return {"Records": [{"messageId": "m1", "body": body}]}


def test_handler_sends_new_jobs_to_queue(env, caplog):
    caplog.set_level(logging.INFO)
    assert scanner_handler.handler(event("acme"), None) == {"batchItemFailures": []}  # baseline
    env["fake"].jobs = [raw(n) for n in range(12)]

    assert scanner_handler.handler(event("acme"), None) == {"batchItemFailures": []}

    assert env["spy"].batch_sizes == [10, 2]
    sqs = boto3.client("sqs")
    attrs = sqs.get_queue_attributes(
        QueueUrl=env["queue_url"], AttributeNames=["ApproximateNumberOfMessages"]
    )
    assert attrs["Attributes"]["ApproximateNumberOfMessages"] == "12"
    message = sqs.receive_message(QueueUrl=env["queue_url"])["Messages"][0]
    job = Job.model_validate_json(message["Body"])
    assert job.company_id == "acme" and job.city == "pune"
    assert json.dumps({"scanned": 1, "new": 12, "errors": {}}) in caplog.text


def test_unknown_company_is_logged_and_skipped(env, caplog):
    caplog.set_level(logging.INFO)
    assert scanner_handler.handler(event("ghost", "acme"), None) == {"batchItemFailures": []}
    assert '"unknown_company": "ghost"' in caplog.text
    assert json.dumps({"scanned": 1, "new": 0, "errors": {}}) in caplog.text


def test_jobs_that_cannot_be_queued_fail_the_batch_and_are_logged(env, caplog):
    scanner_handler.handler(event("acme"), None)  # baseline
    env["fake"].jobs = [raw(1)]
    env["spy"].fail = True

    result = scanner_handler.handler(event("acme"), None)

    assert result == {"batchItemFailures": [{"itemIdentifier": "m1"}]}
    assert "unsent_jobs" in caplog.text and "Backend Engineer 1" in caplog.text
