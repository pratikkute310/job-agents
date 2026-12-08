from datetime import UTC, datetime, timedelta

from jobagents.domain.models import AlertDecision
from jobagents.storage.alertstore import AlertStore

NOW = datetime(2026, 12, 8, 6, 30, tzinfo=UTC)


def decision(similarity: float) -> AlertDecision:
    return AlertDecision(level="digest", reason="ok", similarity=similarity, best_resume="nodejs")


def test_claim_alert_only_once(state_table):
    s = AlertStore(state_table)
    assert s.claim_alert("h1", NOW) is True and s.claim_alert("h1", NOW) is False


def test_release_allows_reclaim(state_table):
    s = AlertStore(state_table)
    s.claim_alert("h1", NOW)
    s.release_alert("h1")
    assert s.claim_alert("h1", NOW) is True


def test_claim_expires_after_45_days_even_before_dynamodb_deletes_it(state_table):
    s = AlertStore(state_table)
    s.claim_alert("h1", NOW)
    item = state_table.get_item(Key={"pk": "ALERT#h1", "sk": "ALERT"})["Item"]
    assert int(item["expires_at"]) == int((NOW + timedelta(days=45)).timestamp())
    assert s.claim_alert("h1", NOW + timedelta(days=44)) is False
    assert s.claim_alert("h1", NOW + timedelta(days=46)) is True


def test_digest_pop_returns_sorted_and_empties(state_table, make_job):
    s = AlertStore(state_table)
    s.add_digest(make_job(external_id="1"), decision(0.5), NOW)
    s.add_digest(make_job(external_id="2"), decision(0.7), NOW + timedelta(minutes=1))
    popped = s.pop_digest()
    assert [(job.external_id, d.similarity) for job, d in popped] == [("2", 0.7), ("1", 0.5)]
    assert popped[0][1].best_resume == "nodejs"
    assert s.pop_digest() == []


def test_digest_items_expire_after_3_days(state_table, make_job):
    s = AlertStore(state_table)
    job = make_job()
    s.add_digest(job, decision(0.5), NOW)
    item = state_table.get_item(Key={"pk": "DIGEST", "sk": f"{NOW.isoformat()}#{job.key_hash}"})[
        "Item"
    ]
    assert int(item["expires_at"]) == int((NOW + timedelta(days=3)).timestamp())


def test_watch_overrides_roundtrip(state_table):
    s = AlertStore(state_table)
    assert s.watch_overrides() == set()
    s.add_watch("acme")
    s.add_watch("zed")
    s.add_watch("acme")
    assert s.watch_overrides() == {"acme", "zed"}


def test_record_skip_keeps_it_for_a_year(state_table):
    AlertStore(state_table).record_skip("h1", NOW)
    item = state_table.get_item(Key={"pk": "SKIP#h1", "sk": "SKIP"})["Item"]
    assert int(item["expires_at"]) == int((NOW + timedelta(days=365)).timestamp())
