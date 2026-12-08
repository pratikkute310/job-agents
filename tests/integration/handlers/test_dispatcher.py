import json
import logging

import boto3
import pytest

from jobagents.handlers import dispatcher
from jobagents.storage.alertstore import AlertStore

HEADER = "id,name,ats,board,cities,tier,search\n"


def companies_csv(watchlist: int, normal: int) -> str:
    rows = [f"w{i},W{i},greenhouse,w{i},pune,watchlist," for i in range(watchlist)]
    rows += [f"n{i},N{i},lever,n{i},pune,normal," for i in range(normal)]
    return HEADER + "\n".join(rows) + "\n"


@pytest.fixture
def env(state_table, monkeypatch):
    s3 = boto3.client("s3")
    s3.create_bucket(Bucket="cfg", CreateBucketConfiguration={"LocationConstraint": "ap-south-1"})
    sqs = boto3.client("sqs")
    queue_url = sqs.create_queue(QueueName="scan")["QueueUrl"]
    monkeypatch.setenv("JA_CONFIG_URI", "s3://cfg/config")
    monkeypatch.setenv("JA_STATE_TABLE", "state")
    monkeypatch.setenv("JA_SCAN_QUEUE_URL", queue_url)
    return {"s3": s3, "sqs": sqs, "queue_url": queue_url, "table": state_table}


def messages(env) -> list[dict]:
    received = env["sqs"].receive_message(QueueUrl=env["queue_url"], MaxNumberOfMessages=10)
    return [json.loads(m["Body"]) for m in received.get("Messages", [])]


def test_handler_enqueues_batches(env):
    env["s3"].put_object(Bucket="cfg", Key="config/companies.csv", Body=companies_csv(30, 5))
    assert dispatcher.handler({"tier": "watchlist"}, None) == {"batches": 2}
    bodies = messages(env)
    assert sorted(len(b["company_ids"]) for b in bodies) == [5, 25]
    assert all(b["tier"] == "watchlist" for b in bodies)


def test_watched_company_is_scanned_with_the_watchlist(env):
    env["s3"].put_object(Bucket="cfg", Key="config/companies.csv", Body=companies_csv(1, 2))
    AlertStore(env["table"]).add_watch("n1")
    assert dispatcher.handler({"tier": "watchlist"}, None) == {"batches": 1}
    assert messages(env)[0]["company_ids"] == ["w0", "n1"]


def test_handler_without_config_enqueues_nothing(env, caplog):
    caplog.set_level(logging.INFO)
    assert dispatcher.handler({"tier": "normal"}, None) == {"batches": 0}
    assert "config missing" in caplog.text
    assert messages(env) == []


def test_local_config_folder_without_companies_enqueues_nothing(env, tmp_path, monkeypatch):
    monkeypatch.setenv("JA_CONFIG_URI", str(tmp_path))
    assert dispatcher.handler({"tier": "normal"}, None) == {"batches": 0}


def test_unknown_tier_is_rejected(env):
    with pytest.raises(ValueError):
        dispatcher.handler({"tier": "urgent"}, None)
