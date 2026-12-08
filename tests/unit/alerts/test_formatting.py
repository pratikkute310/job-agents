from datetime import UTC, datetime, timedelta

from jobagents.alerts.formatting import format_digest, format_job_alert
from jobagents.domain.models import AlertDecision

NOW = datetime(2026, 12, 8, 9, 0, tzinfo=UTC)
DEC = AlertDecision(level="instant", reason="strong match", similarity=0.712, best_resume="nodejs")


def buttons(keyboard):
    return [button for row in keyboard["inline_keyboard"] for button in row]


def test_alert_escapes_html(make_job):
    html, _ = format_job_alert(make_job(title="R&D <Platform> Eng"), DEC, NOW)
    assert "R&amp;D &lt;Platform&gt; Eng" in html


def test_alert_layout(make_job):
    job = make_job(title="Backend Engineer", company_name="Acme", city="pune")
    html, _ = format_job_alert(job, DEC, NOW)
    assert html.splitlines() == [
        "🆕 <b>Backend Engineer</b>",
        "Acme · Pune",
        "found just now",
        "resume: nodejs · match 71%",
    ]


def test_alert_shows_how_long_ago_the_job_was_posted(make_job):
    for delta, text in [
        (timedelta(seconds=20), "posted 1 min ago"),
        (timedelta(minutes=3), "posted 3 min ago"),
        (timedelta(hours=5, minutes=59), "posted 5 h ago"),
        (timedelta(days=1), "posted 1 day ago"),
        (timedelta(days=4), "posted 4 days ago"),
    ]:
        html, _ = format_job_alert(make_job(posted_at=NOW - delta), DEC, NOW)
        assert html.splitlines()[2] == text


def test_alert_names_remote_and_multiple_city_jobs_readably(make_job):
    remote, _ = format_job_alert(make_job(city="remote-india"), DEC, NOW)
    multiple, _ = format_job_alert(make_job(city="multiple"), DEC, NOW)
    assert "Remote (India)" in remote
    assert "Multiple locations" in multiple


def test_alert_buttons(make_job):
    job = make_job(company_id="acme", url="https://example.com/jobs/1")
    _, keyboard = format_job_alert(job, DEC, NOW)
    assert keyboard["inline_keyboard"] == [
        [{"text": "Open", "url": "https://example.com/jobs/1"}],
        [
            {"text": "Skip", "callback_data": f"skip:{job.key_hash}"},
            {"text": "Watch company", "callback_data": "watch:acme"},
        ],
    ]


def test_callback_data_within_64_bytes(make_job):
    job = make_job(company_id="x" * 50, external_id="/job/" + "y" * 200)
    _, keyboard = format_job_alert(job, DEC, NOW)
    callbacks = [b["callback_data"] for b in buttons(keyboard) if "callback_data" in b]
    assert len(callbacks) == 2
    assert all(len(data.encode()) <= 64 for data in callbacks)


def digest_items(make_job, n):
    return [
        (
            make_job(external_id=str(i), title=f"Engineer {i}", url=f"https://example.com/{i}"),
            AlertDecision(level="digest", reason="good match", similarity=0.65, best_resume="java"),
        )
        for i in range(n)
    ]


def test_digest_lists_each_job_as_a_link(make_job):
    text = format_digest(digest_items(make_job, 2), NOW)
    assert '• <a href="https://example.com/0">Engineer 0</a> — Acme, Pune (65%)' in text
    assert '• <a href="https://example.com/1">Engineer 1</a> — Acme, Pune (65%)' in text
    assert "more" not in text


def test_digest_shows_the_top_20_then_a_count(make_job):
    text = format_digest(digest_items(make_job, 23), NOW)
    assert text.count("• <a href=") == 20
    assert "Engineer 19<" in text
    assert "Engineer 20<" not in text
    assert text.splitlines()[-1] == "…and 3 more"


def test_digest_header_has_the_date_and_count(make_job):
    text = format_digest(digest_items(make_job, 23), NOW)
    assert text.splitlines()[0] == "📋 <b>Digest · 8 Dec</b> — 23 jobs"


def test_digest_escapes_html(make_job):
    job = make_job(title="R&D <Eng>", company_name="A&B", url='https://example.com/?a=1&b="2"')
    decision = AlertDecision(level="digest", reason="good match", similarity=0.7, best_resume=None)
    text = format_digest([(job, decision)], NOW)
    assert "R&amp;D &lt;Eng&gt;" in text
    assert "A&amp;B" in text
    assert 'href="https://example.com/?a=1&amp;b=&quot;2&quot;"' in text
