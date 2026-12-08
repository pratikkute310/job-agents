import asyncio

from jobagents.app.runner import run_forever
from jobagents.app.wiring import AppContext
from jobagents.core.settings import Settings
from jobagents.domain.profile import Profile


async def test_run_forever_returns_when_stop_is_set_even_mid_long_poll(fake_telegram):
    # fake_telegram.get_updates blocks like a 50-second long poll
    ctx = AppContext(
        settings=Settings(telegram_chat_id="42"),
        engine=None,
        sessions=None,
        telegram=fake_telegram,
        http=None,
        anthropic=None,
        services=None,
        profile=Profile(title_exclude=[], my_years=3, resumes={}),
    )
    stop = asyncio.Event()
    asyncio.get_running_loop().call_later(0.05, stop.set)
    await asyncio.wait_for(run_forever(ctx, stop), 2)
    assert fake_telegram.offsets == [None]


async def test_run_forever_runs_the_saved_search_schedule(fake_telegram, monkeypatch):
    events: list[object] = []
    jobs = []

    class FakeScheduler:
        def start(self) -> None:
            events.append("start")

        def shutdown(self, wait: bool = True) -> None:
            events.append(("shutdown", wait))

    def fake_build(profile, job):
        jobs.append(job)
        events.append("build")
        return FakeScheduler()

    async def fake_run_saved(services, telegram) -> int:
        events.append(("ran", services, telegram))
        return 0

    monkeypatch.setattr("jobagents.app.runner.build_scheduler", fake_build)
    monkeypatch.setattr("jobagents.app.runner.run_saved_searches", fake_run_saved)
    services = object()
    ctx = AppContext(
        settings=Settings(telegram_chat_id="42"),
        engine=None,
        sessions=None,
        telegram=fake_telegram,
        http=None,
        anthropic=None,
        services=services,
        profile=Profile(title_exclude=[], my_years=3, resumes={}),
    )
    stop = asyncio.Event()
    asyncio.get_running_loop().call_later(0.05, stop.set)
    await asyncio.wait_for(run_forever(ctx, stop), 2)
    assert events == ["build", "start", ("shutdown", False)]
    await jobs[0]()
    assert events[-1] == ("ran", services, fake_telegram)
