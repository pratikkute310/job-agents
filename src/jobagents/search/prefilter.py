"""The free, local prefilter: keep or drop each found job before any paid LLM call.

Rules, first match wins:
1. no target city -> drop ("location")
2. a title_exclude word in the title -> drop ("excluded title")
3. asks for more than my_years + max_years_gap -> drop ("experience")
4. similarity to the closest resume < prefilter_min_similarity -> drop ("low similarity")
5. otherwise -> keep ("ok")
"""

from datetime import datetime

import numpy as np
from pydantic import BaseModel

from jobagents.domain.models import JobCandidate
from jobagents.domain.profile import Profile
from jobagents.domain.textparse import parse_min_years, words_pattern
from jobagents.ml.embeddings import Embedder

DESCRIPTION_CHARS = 1000


class PrefilterResult(BaseModel):
    keep: bool
    reason: str
    similarity: float
    best_resume: str | None


class Prefilter:
    def __init__(self, profile: Profile, resumes: dict[str, str], embedder: Embedder) -> None:
        self._profile = profile
        self._embedder = embedder
        self._resume_names = list(resumes)
        # Resumes are embedded once; each job then costs one embedding.
        self._resume_vectors = embedder.embed(list(resumes.values())) if resumes else None
        self._exclude = words_pattern(profile.title_exclude)

    def check(self, job: JobCandidate, now: datetime) -> PrefilterResult:
        p = self._profile
        if not job.city:
            return _drop("location")
        if self._exclude and self._exclude.search(job.title):
            return _drop("excluded title")
        years = parse_min_years(job.description)
        if years is not None and years > p.my_years + p.max_years_gap:
            return _drop("experience")
        similarity, best = self._closest_resume(job)
        if similarity < p.prefilter_min_similarity:
            return PrefilterResult(
                keep=False, reason="low similarity", similarity=similarity, best_resume=best
            )
        return PrefilterResult(keep=True, reason="ok", similarity=similarity, best_resume=best)

    def _closest_resume(self, job: JobCandidate) -> tuple[float, str | None]:
        if self._resume_vectors is None:
            return 0.0, None
        text = f"{job.title}\n{job.description[:DESCRIPTION_CHARS]}"
        scores = self._resume_vectors @ self._embedder.embed([text])[0]
        best = int(np.argmax(scores))
        return float(scores[best]), self._resume_names[best]


def _drop(reason: str) -> PrefilterResult:
    return PrefilterResult(keep=False, reason=reason, similarity=0.0, best_resume=None)
