import pytest

from jobagents.integrations.ats.detect import build_rows, detect_ats


@pytest.mark.parametrize(
    "url,expected",
    [
        ("https://boards.greenhouse.io/acme", ("greenhouse", "acme")),
        ("https://job-boards.greenhouse.io/acme/jobs/123", ("greenhouse", "acme")),
        ("https://boards.greenhouse.io/embed/job_board?for=acme", ("greenhouse", "acme")),
        ("https://jobs.lever.co/acme", ("lever", "acme")),
        ("https://jobs.lever.co/acme/5c1a2b3c-0001", ("lever", "acme")),
        ("https://jobs.ashbyhq.com/acme", ("ashby", "acme")),
        ("https://careers.smartrecruiters.com/AcmeInc", ("smartrecruiters", "AcmeInc")),
        ("https://jobs.smartrecruiters.com/AcmeInc/744000012345", ("smartrecruiters", "AcmeInc")),
        (
            "https://acme.wd5.myworkdayjobs.com/en-US/External",
            ("workday", "acme.wd5.myworkdayjobs.com|External"),
        ),
        (
            "https://acme.wd1.myworkdayjobs.com/Careers/job/x",
            ("workday", "acme.wd1.myworkdayjobs.com|Careers"),
        ),
        ("jobs.lever.co/acme", ("lever", "acme")),
        ("  https://JOBS.LEVER.CO/acme  ", ("lever", "acme")),
        ("https://acme.com/careers", None),
        ("https://boards.greenhouse.io/", None),
        ("https://acme.wd5.myworkdayjobs.com/", None),
        ("", None),
    ],
)
def test_detect_ats(url, expected):
    assert detect_ats(url) == expected


def test_build_rows_splits_unsupported():
    cs, bad = build_rows(
        [
            {
                "name": "Acme Corp",
                "careers_url": "https://jobs.lever.co/acme",
                "cities": "pune;bangalore",
                "tier": "watchlist",
            },
            {
                "name": "Zed",
                "careers_url": "https://zed.com/jobs",
                "cities": "pune",
                "tier": "normal",
            },
        ]
    )
    assert cs[0].id == "acme-corp" and cs[0].cities == ["pune", "bangalore"]
    assert cs[0].ats == "lever" and cs[0].board == "acme" and cs[0].tier == "watchlist"
    assert bad[0]["name"] == "Zed"


def test_build_rows_searches_workday_for_india_by_default():
    cs, _ = build_rows(
        [
            {
                "name": "Big Co",
                "careers_url": "https://bigco.wd5.myworkdayjobs.com/en-US/External",
                "cities": "Pune; Hyderabad",
                "tier": "normal",
            },
            {
                "name": "Other Co",
                "careers_url": "https://other.wd1.myworkdayjobs.com/Careers",
                "cities": "pune",
                "tier": "normal",
                "search": "Pune",
            },
        ]
    )
    assert cs[0].search == "India" and cs[0].cities == ["pune", "hyderabad"]
    assert cs[1].search == "Pune"


def test_build_rows_makes_ids_from_names():
    cs, _ = build_rows(
        [
            {
                "name": "  J.P. Morgan & Co.  ",
                "careers_url": "https://jobs.lever.co/jpm",
                "cities": "pune",
                "tier": "",
            }
        ]
    )
    assert cs[0].id == "j-p-morgan-co"
    assert cs[0].tier == "normal"  # blank tier means normal
