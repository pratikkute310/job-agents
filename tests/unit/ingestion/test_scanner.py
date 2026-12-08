import asyncio
from datetime import UTC, datetime

import httpx
import pytest

from jobagents.domain.models import RawJob
from jobagents.ingestion import connectors
from jobagents.ingestion.scanner import scan_batch
from jobagents.storage.snapshot import SnapshotStore

NOW = datetime(2026, 12, 8, 6, 30, tzinfo=UTC)


def raw(external_id: str, location: str) -> RawJob:
    return RawJob(
        external_id=external_id,
        title=f"Backend Engineer {external_id}",
        location_text=location,
        url=f"https://example.com/{external_id}",
        posted_at=None,
        description="Node.js and AWS",
    )


class FakeConnector:
    """Returns the jobs (or raises the error) set for each company id."""

    def __init__(self):
        self.boards: dict[str, list[RawJob] | Exception] = {}
        self.active = self.max_active = 0

    async def fetch(self, company, client):
        self.active += 1
        self.max_active = max(self.max_active, self.active)
        await asyncio.sleep(0.01)
        self.active -= 1
        result = self.boards[company.id]
        if isinstance(result, Exception):
            raise result
        return result


@pytest.fixture
def fake(monkeypatch):
    connector = FakeConnector()
    monkeypatch.setitem(connectors._CONNECTORS, "greenhouse", connector)
    return connector


async def test_baseline_scan_emits_nothing(state_table, profile, company_factory, fake):
    fake.boards["acme"] = [raw("p1", "Pune, India")]
    report = await scan_batch(
        [company_factory("greenhouse", "acme")], profile, SnapshotStore(state_table), NOW
    )
    assert report.new_jobs == [] and report.errors == {}


async def test_second_scan_emits_only_new_target_city_jobs(
    state_table, profile, company_factory, fake
):
    store, acme = SnapshotStore(state_table), company_factory("greenhouse", "acme")
    fake.boards["acme"] = [raw("p1", "Pune, India")]
    await scan_batch([acme], profile, store, NOW)
    fake.boards["acme"] = [
        raw("p1", "Pune, India"),
        raw("p2", "Bengaluru, Karnataka, India"),
        raw("m1", "Mumbai, India"),
    ]
    report = await scan_batch([acme], profile, store, NOW)
    assert [j.external_id for j in report.new_jobs] == ["p2"]
    job = report.new_jobs[0]
    assert job.city == "bangalore" and job.company_id == "acme" and job.company_name == "Acme"
    assert job.source == "greenhouse" and job.first_seen_at == NOW
    assert job.title == "Backend Engineer p2" and job.description == "Node.js and AWS"


async def test_multiple_locations_kept_only_for_target_offices(
    state_table, profile, company_factory, fake
):
    store = SnapshotStore(state_table)
    pune_office = company_factory("greenhouse", "a", cities=["pune"], company_id="pune-co")
    mumbai_only = company_factory("greenhouse", "b", cities=["mumbai"], company_id="mumbai-co")
    fake.boards = {"pune-co": [], "mumbai-co": []}
    await scan_batch([pune_office, mumbai_only], profile, store, NOW)  # baselines
    fake.boards = {"pune-co": [raw("x1", "2 Locations")], "mumbai-co": [raw("y1", "3 Locations")]}
    report = await scan_batch([pune_office, mumbai_only], profile, store, NOW)
    assert [(j.company_id, j.city) for j in report.new_jobs] == [("pune-co", "multiple")]


async def test_one_failing_company_does_not_block_others(
    state_table, profile, company_factory, fake
):
    store = SnapshotStore(state_table)
    bad = company_factory("greenhouse", "bad", company_id="bad")
    good = company_factory("greenhouse", "good", company_id="good")
    fake.boards = {"bad": httpx.ConnectTimeout("timed out"), "good": []}
    await scan_batch([bad, good], profile, store, NOW)
    fake.boards["good"] = [raw("g1", "Hyderabad, India")]
    report = await scan_batch([bad, good], profile, store, NOW)
    assert "bad" in report.errors and "ConnectTimeout" in report.errors["bad"]
    assert [j.company_id for j in report.new_jobs] == ["good"]


async def test_a_broken_board_value_is_an_error_not_a_crash(
    state_table, profile, company_factory, fake
):
    fake.boards["acme"] = ValueError("not enough values to unpack")
    report = await scan_batch(
        [company_factory("greenhouse", "acme")], profile, SnapshotStore(state_table), NOW
    )
    assert "ValueError" in report.errors["acme"]


async def test_at_most_ten_boards_are_fetched_at_once(state_table, profile, company_factory, fake):
    companies = [company_factory("greenhouse", f"b{i}", company_id=f"c{i}") for i in range(25)]
    fake.boards = {c.id: [] for c in companies}
    report = await scan_batch(companies, profile, SnapshotStore(state_table), NOW)
    assert report.errors == {}
    assert fake.max_active == 10
