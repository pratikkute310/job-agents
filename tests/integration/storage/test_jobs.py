from datetime import UTC, datetime

from jobagents.domain.scoring import JobScore
from jobagents.storage.jobs import JobStore
from jobagents.storage.tables import EMBEDDING_DIMENSIONS, JobRow, ScoreRow

NOW = datetime(2026, 12, 9, 9, 0, tzinfo=UTC)


async def test_count_by_status_groups_the_jobs(sessions, job_row_fields):
    statuses = ["found", "found", "scored"]
    async with sessions() as s:
        s.add_all(
            JobRow(**job_row_fields(external_id=str(i), dedupe_key=f"k{i}", status=status))
            for i, status in enumerate(statuses)
        )
        await s.commit()
    assert await JobStore(sessions).count_by_status() == {"found": 2, "scored": 1}


async def test_count_by_status_is_empty_without_jobs(sessions):
    assert await JobStore(sessions).count_by_status() == {}


async def test_add_new_skips_known_and_repeated_jobs(sessions, make_job):
    store = JobStore(sessions)
    first = await store.add_new([make_job(external_id="1"), make_job(external_id="1")], NOW)
    again = await store.add_new(
        [make_job(external_id="1"), make_job(external_id="2", title="Other")], NOW
    )
    assert [j.external_id for j in first] == ["1"] and [j.external_id for j in again] == ["2"]
    assert first[0].status == "found" and first[0].id > 0 and first[0].first_seen_at == NOW


async def test_same_title_company_city_from_another_source_is_skipped(sessions, make_job):
    store = JobStore(sessions)
    await store.add_new([make_job(source="freehire", external_id="slug-1")], NOW)
    later = await store.add_new([make_job(source="greenhouse", external_id="99")], NOW)
    assert later == []
    assert await store.count_by_status() == {"found": 1}


async def test_set_link_detects_a_duplicate_url(sessions, make_job):
    store = JobStore(sessions)
    a, b = await store.add_new(
        [make_job(external_id="1"), make_job(external_id="2", title="B")], NOW
    )
    url = "https://boards.greenhouse.io/acme/jobs/9"
    assert await store.set_link(a.id, f"{url}?utm_source=x", "greenhouse", "acme")
    assert not await store.set_link(b.id, url, "greenhouse", "acme")
    assert (await store.count_by_status())["duplicate"] == 1
    assert await store.set_link(a.id, url, "greenhouse", "acme")  # same job again is fine


async def test_mark_embedding_and_score(sessions, make_job):
    store = JobStore(sessions)
    (job,) = await store.add_new([make_job()], NOW)
    await store.mark(job.id, "scored", "fit 84")
    await store.set_embedding(job.id, [0.1] * EMBEDDING_DIMENSIONS)
    score = JobScore(
        score=84, reasons=["Node + AWS"], base_resume="node", keywords_hit=3, keywords_total=4
    )
    await store.save_score(job.id, score, "claude-haiku-5-5")
    await store.save_score(job.id, score.model_copy(update={"score": 90}), "claude-haiku-5-5")
    async with sessions() as s:
        row = await s.get(JobRow, job.id)
        saved = await s.get(ScoreRow, job.id)
    assert row is not None and (row.status, row.status_reason) == ("scored", "fit 84")
    assert row.embedding is not None and len(row.embedding) == EMBEDDING_DIMENSIONS
    assert saved is not None and saved.score == 90 and saved.reasons == ["Node + AWS"]


async def test_forgotten_jobs_are_new_again(sessions, make_job):
    store = JobStore(sessions)
    now = datetime(2026, 12, 8, tzinfo=UTC)
    first, second = await store.add_new(
        [make_job(external_id="1", title="SRE"), make_job(external_id="2", title="SDE")], now
    )
    await store.set_link(first.id, "https://example.com/jobs/1", None, None)
    await store.forget([first.id])
    again = await store.add_new([make_job(external_id="1", title="SRE")], now)
    assert [job.external_id for job in again] == ["1"]
    assert await store.set_link(again[0].id, "https://example.com/jobs/1", None, None)
    assert await store.count_by_status() == {"found": 2}
