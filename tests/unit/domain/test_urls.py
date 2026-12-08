import pytest

from jobagents.domain.urls import canonical_url


def test_canonical_url_drops_tracking_and_keeps_ids():
    url = "https://www.Stripe.com/jobs/listing/x/?gh_jid=123&utm_source=freehire.me"
    assert canonical_url(url) == "stripe.com/jobs/listing/x?gh_jid=123"


@pytest.mark.parametrize(
    "a,b",
    [
        ("https://jobs.lever.co/acme/1?b=2&a=1", "http://jobs.lever.co/acme/1/?a=1&b=2&ref=x"),
        ("https://acme.com/careers/#apply", "https://ACME.com/careers?src=freehire&source=li"),
        ("https://boards.greenhouse.io/acme/jobs/9?gh_src=abc", "boards.greenhouse.io/acme/jobs/9"),
    ],
)
def test_same_posting_gets_the_same_key(a, b):
    assert canonical_url(a) == canonical_url(b)


def test_path_case_is_kept():
    assert canonical_url("https://acme.com/Jobs/ABC") == "acme.com/Jobs/ABC"
