"""How well a job fits: the LLM's score and a keyword coverage figure computed without it."""

from pydantic import BaseModel, Field

from jobagents.domain.textparse import words_pattern


class JobScore(BaseModel):
    score: int = Field(ge=0, le=100)
    reasons: list[str]
    base_resume: str  # which of your resumes fits best
    missing_skills: list[str] = []
    keywords_hit: int
    keywords_total: int


def keyword_coverage(keywords: list[str], resume_texts: list[str]) -> tuple[int, int]:
    """(found, total): how many of the job's keywords appear in any resume as a whole word,
    ignoring case. Blank and repeated keywords are counted once or not at all."""
    unique = list(dict.fromkeys(k.strip().lower() for k in keywords if k.strip()))
    text = "\n".join(resume_texts)
    hit = 0
    for keyword in unique:
        pattern = words_pattern([keyword])
        if pattern is not None and pattern.search(text):
            hit += 1
    return hit, len(unique)
