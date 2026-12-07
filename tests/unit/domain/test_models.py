import pytest
from pydantic import ValidationError

from jobagents.domain.models import Company


def test_job_key_and_hash_are_stable(make_job):
    j = make_job()
    assert j.key == "acme:123"
    assert len(j.key_hash) == 16 and j.key_hash == make_job().key_hash


def test_key_hash_differs_between_jobs(make_job):
    assert make_job(external_id="123").key_hash != make_job(external_id="124").key_hash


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
