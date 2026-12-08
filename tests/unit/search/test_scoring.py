from jobagents.llm.models import HAIKU
from jobagents.search.scoring import ScoreOutput, Scorer


def output(**overrides):
    fields = {
        "score": 84,
        "reasons": ["Node + AWS"],
        "base_resume": "nodejs",
        "missing_skills": [],
        "job_keywords": ["ignored"],
    }
    return ScoreOutput(**{**fields, **overrides})


async def test_score_uses_job_skills_for_coverage(fake_llm, make_stored_job):
    fake_llm.responses["score"] = [output()]
    scorer = Scorer(fake_llm, {"nodejs": "Node.js AWS Kafka"})
    s = await scorer.score(make_stored_job(skills=["nodejs", "aws", "go"]))
    assert (s.score, s.keywords_hit, s.keywords_total) == (84, 1, 3)
    assert s.reasons == ["Node + AWS"] and s.base_resume == "nodejs"
    call = fake_llm.calls[0]
    assert (call["task"], call["model"], call["effort"]) == ("score", HAIKU, "low")


async def test_without_job_skills_the_models_keywords_are_used(fake_llm, make_stored_job):
    fake_llm.responses["score"] = [output(job_keywords=["kafka", "aws", "rust"])]
    s = await Scorer(fake_llm, {"nodejs": "Node.js AWS Kafka"}).score(make_stored_job(skills=[]))
    assert (s.keywords_hit, s.keywords_total) == (2, 3)


async def test_unknown_base_resume_falls_back(fake_llm, make_stored_job):
    fake_llm.responses["score"] = [output(base_resume="python")]
    scorer = Scorer(fake_llm, {"nodejs": "Node.js", "java": "Java Spring"})
    assert (await scorer.score(make_stored_job())).base_resume == "nodejs"


async def test_score_and_lists_are_kept_in_bounds(fake_llm, make_stored_job):
    fake_llm.responses["score"] = [output(score=130, reasons=["x" * 300, "b", "c", "d"])]
    s = await Scorer(fake_llm, {"nodejs": "Node.js"}).score(make_stored_job())
    assert s.score == 100 and len(s.reasons) == 3 and len(s.reasons[0]) <= 100


async def test_prompts_hold_the_resumes_and_job_but_never_contact_details(
    fake_llm, make_stored_job
):
    fake_llm.responses["score"] = [output()]
    resume = "Jane Doe\njane.doe@example.com | +91 98765 43210\nNode.js, AWS Lambda, Kafka"
    job = make_stored_job(title="Backend Engineer", description="Build APIs. 3+ years.")
    await Scorer(fake_llm, {"nodejs": resume}).score(job)
    call = fake_llm.calls[0]
    assert '<resume name="nodejs">' in call["system"] and "Kafka" in call["system"]
    assert "jane.doe@example.com" not in call["system"] and "98765" not in call["system"]
    assert "Backend Engineer" in call["user"] and "Build APIs" in call["user"]
    assert "3" in call["user"]  # required experience, parsed from the text
