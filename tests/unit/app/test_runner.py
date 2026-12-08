import asyncio

from jobagents.app.runner import run_forever
from jobagents.app.wiring import AppContext
from jobagents.core.settings import Settings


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
        profile=None,
    )
    stop = asyncio.Event()
    asyncio.get_running_loop().call_later(0.05, stop.set)
    await asyncio.wait_for(run_forever(ctx, stop), 2)
    assert fake_telegram.offsets == [None]
