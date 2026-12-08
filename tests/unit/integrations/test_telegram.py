import json
import logging

import httpx
import pytest

from jobagents.integrations.telegram import TelegramClient, TelegramError

TOKEN = "123:secret-token"
API = f"https://api.telegram.org/bot{TOKEN}"


@pytest.fixture
async def client():
    telegram = TelegramClient(TOKEN, "42")
    yield telegram
    await telegram.aclose()


async def test_send_posts_html_to_the_chat_and_returns_the_message_id(client, respx_mock):
    route = respx_mock.post(f"{API}/sendMessage").respond(
        json={"ok": True, "result": {"message_id": 99}}
    )
    markup = {"inline_keyboard": [[{"text": "Open", "url": "https://example.com"}]]}
    assert await client.send("<b>hi</b>", markup) == 99
    assert json.loads(route.calls[0].request.content) == {
        "chat_id": "42",
        "text": "<b>hi</b>",
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
        "reply_markup": markup,
    }


async def test_send_without_buttons_has_no_reply_markup(client, respx_mock):
    route = respx_mock.post(f"{API}/sendMessage").respond(
        json={"ok": True, "result": {"message_id": 1}}
    )
    await client.send("hi")
    assert "reply_markup" not in json.loads(route.calls[0].request.content)


async def test_errors_never_contain_the_token(client, respx_mock):
    respx_mock.post(f"{API}/sendMessage").respond(401, json={"description": "Unauthorized"})
    with pytest.raises(TelegramError) as err:
        await client.send("hi")
    assert TOKEN not in str(err.value)
    assert "401" in str(err.value) and "Unauthorized" in str(err.value)
    assert err.value.__context__ is None  # no chained httpx error that would print the URL


async def test_network_error_raises_without_leaking_the_token(client, respx_mock):
    respx_mock.post(f"{API}/sendMessage").mock(side_effect=httpx.ConnectError("boom"))
    with pytest.raises(TelegramError) as err:
        await client.send("hi")
    assert TOKEN not in str(err.value)
    assert err.value.__suppress_context__


async def test_answer_callback(client, respx_mock):
    route = respx_mock.post(f"{API}/answerCallbackQuery").respond(json={"ok": True, "result": True})
    await client.answer_callback("cb1", "Skipped")
    assert json.loads(route.calls[0].request.content) == {
        "callback_query_id": "cb1",
        "text": "Skipped",
    }


async def test_get_updates_returns_the_result_list(client, respx_mock):
    route = respx_mock.post(f"{API}/getUpdates").respond(
        json={"ok": True, "result": [{"update_id": 7}]}
    )
    assert await client.get_updates(offset=None, timeout=1) == [{"update_id": 7}]
    assert json.loads(route.calls[0].request.content) == {"timeout": 1}


async def test_get_updates_long_polls_from_an_offset(client, respx_mock):
    route = respx_mock.post(f"{API}/getUpdates").respond(json={"ok": True, "result": []})
    assert await client.get_updates(offset=5, timeout=30) == []
    assert json.loads(route.calls[0].request.content) == {"offset": 5, "timeout": 30}
    assert route.calls[0].request.extensions["timeout"]["read"] == 40  # long poll + 10 s


def test_httpx_request_log_is_quiet():
    # httpx logs every request URL at INFO, and the URL contains the token.
    assert logging.getLogger("httpx").getEffectiveLevel() >= logging.WARNING
