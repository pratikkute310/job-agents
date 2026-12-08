import json
import logging

import httpx
import pytest
import respx

from jobagents.integrations.telegram import TelegramClient, TelegramError

TOKEN = "123:secret-token"
API = f"https://api.telegram.org/bot{TOKEN}"


@respx.mock
def test_send_posts_html_message_to_the_chat():
    route = respx.post(f"{API}/sendMessage").mock(return_value=httpx.Response(200, json={}))
    markup = {"inline_keyboard": [[{"text": "Open", "url": "https://example.com"}]]}
    TelegramClient(TOKEN, "42", dry_run=False).send("<b>hi</b>", markup)
    assert route.call_count == 1
    assert json.loads(route.calls[0].request.content) == {
        "chat_id": "42",
        "text": "<b>hi</b>",
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
        "reply_markup": markup,
    }


@respx.mock
def test_send_without_buttons_has_no_reply_markup():
    route = respx.post(f"{API}/sendMessage").mock(return_value=httpx.Response(200, json={}))
    TelegramClient(TOKEN, "42", dry_run=False).send("hi")
    assert "reply_markup" not in json.loads(route.calls[0].request.content)


@respx.mock
def test_send_raises_on_error_without_leaking_the_token():
    respx.post(f"{API}/sendMessage").mock(
        return_value=httpx.Response(400, json={"ok": False, "description": "chat not found"})
    )
    with pytest.raises(TelegramError) as error:
        TelegramClient(TOKEN, "42", dry_run=False).send("hi")
    assert "chat not found" in str(error.value)
    assert TOKEN not in str(error.value)
    assert error.value.__context__ is None  # no chained httpx error that would print the URL


@respx.mock
def test_network_error_raises_without_leaking_the_token():
    respx.post(f"{API}/sendMessage").mock(side_effect=httpx.ConnectError("boom"))
    with pytest.raises(TelegramError) as error:
        TelegramClient(TOKEN, "42", dry_run=False).send("hi")
    assert TOKEN not in str(error.value)
    assert error.value.__suppress_context__


@respx.mock
def test_dry_run_makes_no_http_call(caplog):
    route = respx.post(f"{API}/sendMessage")
    with caplog.at_level(logging.INFO, logger="jobagents.integrations.telegram"):
        TelegramClient(TOKEN, "42", dry_run=True).send("<b>hi</b>")
    assert route.call_count == 0
    assert "<b>hi</b>" in caplog.text


@respx.mock
def test_answer_callback():
    route = respx.post(f"{API}/answerCallbackQuery").mock(return_value=httpx.Response(200, json={}))
    TelegramClient(TOKEN, "42", dry_run=False).answer_callback("cb1", "Skipped")
    assert json.loads(route.calls[0].request.content) == {
        "callback_query_id": "cb1",
        "text": "Skipped",
    }


@respx.mock
def test_get_updates_long_polls_from_an_offset():
    route = respx.post(f"{API}/getUpdates").mock(
        return_value=httpx.Response(200, json={"ok": True, "result": [{"update_id": 5}]})
    )
    updates = TelegramClient(TOKEN, "42", dry_run=False).get_updates(offset=5, timeout=30)
    assert updates == [{"update_id": 5}]
    assert json.loads(route.calls[0].request.content) == {"offset": 5, "timeout": 30}


@respx.mock
def test_get_updates_error_does_not_leak_the_token():
    respx.post(f"{API}/getUpdates").mock(side_effect=httpx.ReadTimeout("slow"))
    with pytest.raises(TelegramError) as error:
        TelegramClient(TOKEN, "42", dry_run=False).get_updates(offset=None, timeout=1)
    assert TOKEN not in str(error.value)
