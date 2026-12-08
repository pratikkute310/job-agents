from sqlalchemy.exc import OperationalError

from jobagents.app.wiring import AppServices
from jobagents.storage.jobs import JobStore


async def test_status_text_counts_the_stored_jobs(sessions):
    text = await AppServices(JobStore(sessions)).status_text()
    assert text == "✅ Running · database ok · jobs stored: 0"


class BrokenJobs:
    async def count_by_status(self) -> dict[str, int]:
        raise OperationalError("select", {}, Exception("connection refused"))


async def test_status_text_when_the_database_is_down():
    text = await AppServices(BrokenJobs()).status_text()
    assert "database unreachable" in text and "✅" not in text
