"""Jobs in Postgres. A job is stored once, whichever source found it first."""

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from jobagents.domain.models import JobCandidate, JobStatus, StoredJob
from jobagents.domain.scoring import JobScore
from jobagents.domain.urls import canonical_url
from jobagents.storage.tables import JobRow, ScoreRow


class JobStore:
    def __init__(self, sessions: async_sessionmaker[AsyncSession]) -> None:
        self._sessions = sessions

    async def add_new(self, jobs: list[JobCandidate], now: datetime) -> list[StoredJob]:
        """Store the jobs not seen before, in order, with status "found"; return only those.

        A job is skipped when its (source, external_id) or its company|title|city key is
        already stored, including earlier in the same list.
        """
        added: list[StoredJob] = []
        async with self._sessions() as session:
            for job in jobs:
                values = {
                    **job.model_dump(),
                    "dedupe_key": job.dedupe_key,
                    "first_seen_at": now,
                    "status": "found",
                    "status_reason": "",
                }
                # No conflict target: any unique constraint (source+id, dedupe_key) skips it.
                query = insert(JobRow).values(**values).on_conflict_do_nothing().returning(JobRow)
                row = (await session.execute(query)).scalar_one_or_none()
                if row is not None:
                    added.append(_stored(row))
            await session.commit()
        return added

    async def mark(self, job_id: int, status: JobStatus, reason: str = "") -> None:
        await self._update(job_id, status=status, status_reason=reason)

    async def set_link(
        self, job_id: int, apply_url: str, ats: str | None, ats_board: str | None
    ) -> bool:
        """Store the job's real apply link. If another job already has the same link, this
        one is marked "duplicate" and False is returned."""
        try:
            await self._update(
                job_id,
                apply_url=apply_url,
                url_key=canonical_url(apply_url),
                ats=ats,
                ats_board=ats_board,
            )
        except IntegrityError:
            await self.mark(job_id, "duplicate", "same link as an earlier job")
            return False
        return True

    async def set_embedding(self, job_id: int, vector: list[float]) -> None:
        await self._update(job_id, embedding=vector)

    async def save_score(self, job_id: int, score: JobScore, model: str) -> None:
        """Store (or replace) the job's fit score."""
        values = {**score.model_dump(), "job_id": job_id, "model": model}
        values["created_at"] = datetime.now(UTC)
        query = insert(ScoreRow).values(**values)
        query = query.on_conflict_do_update(
            index_elements=[ScoreRow.job_id],
            set_={key: query.excluded[key] for key in values if key != "job_id"},
        )
        async with self._sessions() as session:
            await session.execute(query)
            await session.commit()

    async def forget(self, job_ids: list[int]) -> None:
        """Delete jobs, so the next search that finds them treats them as new."""
        if not job_ids:
            return
        async with self._sessions() as session:
            await session.execute(delete(JobRow).where(JobRow.id.in_(job_ids)))
            await session.commit()

    async def count_by_status(self) -> dict[str, int]:
        """How many jobs are in each status; statuses with no jobs are left out."""
        query = select(JobRow.status, func.count()).group_by(JobRow.status)
        async with self._sessions() as session:
            rows = (await session.execute(query)).all()
        return {status: count for status, count in rows}

    async def _update(self, job_id: int, **values: Any) -> None:
        async with self._sessions() as session:
            await session.execute(update(JobRow).where(JobRow.id == job_id).values(**values))
            await session.commit()


def _stored(row: JobRow) -> StoredJob:
    return StoredJob(
        id=row.id,
        source=row.source,
        external_id=row.external_id,
        origin=row.origin,
        title=row.title,
        company=row.company,
        location_text=row.location_text,
        city=row.city,
        url=row.url,
        posted_at=row.posted_at,
        description=row.description,
        skills=list(row.skills),
        experience_min=row.experience_min,
        first_seen_at=row.first_seen_at,
        status=row.status,  # validated against JobStatus here
        apply_url=row.apply_url,
        ats=row.ats,
        ats_board=row.ats_board,
    )
