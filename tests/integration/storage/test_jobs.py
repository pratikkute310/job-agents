from jobagents.storage.jobs import JobStore
from jobagents.storage.tables import JobRow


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
