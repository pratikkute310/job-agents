"""The fast filter: instant alert, digest or drop for each new job, with no LLM call.

Rules, first match wins:
1. no target city -> drop ("location")
2. a title_exclude word in the title -> drop ("excluded title")
3. asks for more than my_years + max_years_gap -> drop ("experience")
4. similarity to the closest resume >= instant threshold and a title_include word -> instant
5. similarity >= digest threshold -> digest
6. otherwise -> drop ("low similarity")
An instant alert during quiet hours becomes a digest item ("quiet hours").
"""

import re
from datetime import datetime
from zoneinfo import ZoneInfo

import numpy as np

from jobagents.domain.models import AlertDecision, Job
from jobagents.domain.profile import Profile
from jobagents.domain.textparse import parse_min_years
from jobagents.ml.embeddings import Embedder

DESCRIPTION_CHARS = 1000


def in_quiet_hours(now: datetime, profile: Profile) -> bool:
    """Whether `now` falls in the quiet window, in the profile's timezone (it may wrap midnight)."""
    local = now.astimezone(ZoneInfo(profile.timezone)).time()
    start, end = profile.quiet_start, profile.quiet_end
    if start <= end:
        return start <= local < end
    return local >= start or local < end


class FastFilter:
    def __init__(self, profile: Profile, resumes: dict[str, str], embedder: Embedder) -> None:
        self._profile = profile
        self._embedder = embedder
        self._resume_names = list(resumes)
        # Resumes are embedded once; each job then costs one embedding.
        self._resume_vectors = embedder.embed(list(resumes.values())) if resumes else None
        self._include = _words_pattern(profile.title_include)
        self._exclude = _words_pattern(profile.title_exclude)

    def decide(self, job: Job, now: datetime) -> AlertDecision:
        p = self._profile
        if not job.city:
            return _drop("location")
        if self._exclude and self._exclude.search(job.title):
            return _drop("excluded title")
        years = parse_min_years(job.description)
        if years is not None and years > p.my_years + p.max_years_gap:
            return _drop("experience")

        similarity, best = self._closest_resume(job)

        def decision(level: str, reason: str) -> AlertDecision:
            return AlertDecision.model_validate(
                {"level": level, "reason": reason, "similarity": similarity, "best_resume": best}
            )

        title_wanted = bool(self._include and self._include.search(job.title))
        if similarity >= p.instant_min_similarity and title_wanted:
            if in_quiet_hours(now, p):
                return decision("digest", "quiet hours")
            return decision("instant", "strong match")
        if similarity >= p.digest_min_similarity:
            strong = similarity >= p.instant_min_similarity
            return decision("digest", "title not in your list" if strong else "good match")
        return decision("drop", "low similarity")

    def _closest_resume(self, job: Job) -> tuple[float, str | None]:
        if self._resume_vectors is None:
            return 0.0, None
        text = f"{job.title}\n{job.description[:DESCRIPTION_CHARS]}"
        scores = self._resume_vectors @ self._embedder.embed([text])[0]
        best = int(np.argmax(scores))
        return float(scores[best]), self._resume_names[best]


def _drop(reason: str) -> AlertDecision:
    return AlertDecision(level="drop", reason=reason, similarity=0.0, best_resume=None)


def _words_pattern(terms: list[str]) -> re.Pattern[str] | None:
    """Match terms as whole words: "intern" not in "Internal", but ".net" in "ASP.NET"."""
    parts = []
    for term in (t.strip().lower() for t in terms):
        if not term:
            continue
        before = r"(?<![a-z0-9])" if term[0].isalnum() else ""
        after = r"(?![a-z0-9])" if term[-1].isalnum() else ""
        parts.append(f"{before}{re.escape(term)}{after}")
    return re.compile("|".join(parts), re.IGNORECASE) if parts else None
