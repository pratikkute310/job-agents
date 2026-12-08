import pytest
from pydantic import ValidationError

from jobagents.domain.models import Company


def test_dedupe_key_ignores_case_and_punctuation(make_job):
    a = make_job(company="Acme, Inc.", title="Backend Engineer - Node.js", city="pune")
    b = make_job(company="ACME Inc", title="backend engineer  node js", city="pune")
    assert a.dedupe_key == b.dedupe_key == "acme inc|backend engineer node js|pune"


def test_dedupe_key_differs_by_city(make_job):
    assert make_job(city="pune").dedupe_key != make_job(city="bangalore").dedupe_key


def test_stored_job_is_a_candidate_with_an_id_and_status(make_stored_job):
    job = make_stored_job(id=7, status="scored")
    assert (job.id, job.status, job.apply_url) == (7, "scored", None)
    assert job.dedupe_key == "acme|backend engineer|pune"


def test_stored_job_rejects_an_unknown_status(make_stored_job):
    with pytest.raises(ValidationError):
        make_stored_job(status="applied-ish")


def test_description_truncated_to_4000_chars(make_job):
    assert len(make_job(description="x" * 5000).description) == 4000


def test_company_rejects_unknown_ats():
    with pytest.raises(ValidationError):
        Company(id="a", name="A", ats="taleo", board="b", cities=["pune"], tier="normal")


def test_company_cities_are_normalised_to_lowercase():
    c = Company(
        id="a", name="A", ats="lever", board="b", cities=[" Pune", "BANGALORE"], tier="normal"
    )
    assert c.cities == ["pune", "bangalore"]


def test_company_id_longer_than_50_chars_is_rejected():
    # watch:{id} must fit in Telegram's 64-byte callback data
    with pytest.raises(ValidationError):
        Company(id="x" * 51, name="A", ats="lever", board="b", cities=["pune"], tier="normal")
