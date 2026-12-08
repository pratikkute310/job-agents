import base64
import json

import boto3
import httpx
import pytest
import respx

from jobagents.handlers import telegram_webhook
from jobagents.integrations import aws, telegram
from jobagents.storage.alertstore import AlertStore

TOKEN = "123:secret-token"
ANSWER_URL = f"https://api.telegram.org/bot{TOKEN}/answerCallbackQuery"
SECRET = "webhook-secret"


@pytest.fixture
def env(state_table, monkeypatch):
    ssm = boto3.client("ssm")
    ssm.put_parameter(Name="/ja/token", Value=TOKEN, Type="SecureString")
    ssm.put_parameter(Name="/ja/chat", Value="42", Type="SecureString")
    ssm.put_parameter(Name="/ja/secret", Value=SECRET, Type="SecureString")
    monkeypatch.setenv("JA_STATE_TABLE", "state")
    monkeypatch.setenv("JA_DRY_RUN", "false")
    monkeypatch.setenv("JA_TELEGRAM_TOKEN_PARAM", "/ja/token")
    monkeypatch.setenv("JA_TELEGRAM_CHAT_ID_PARAM", "/ja/chat")
    monkeypatch.setenv("JA_TELEGRAM_SECRET_PARAM", "/ja/secret")
    aws.get_param.cache_clear()
    telegram.telegram_client.cache_clear()
    yield state_table
    aws.get_param.cache_clear()
    telegram.telegram_client.cache_clear()


def tap(data, chat_id=42):
    return {
        "update_id": 1,
        "callback_query": {
            "id": "cb1",
            "data": data,
            "message": {"message_id": 7, "chat": {"id": chat_id}},
        },
    }


def event(update, secret=SECRET, header="x-telegram-bot-api-secret-token", base64_body=False):
    body = json.dumps(update)
    if base64_body:
        body = base64.b64encode(body.encode()).decode()
    headers = {"content-type": "application/json"}
    if secret is not None:
        headers[header] = secret
    return {"headers": headers, "body": body, "isBase64Encoded": base64_body}


def answered(route):
    return [json.loads(call.request.content)["text"] for call in route.calls]


@respx.mock
def test_webhook_rejects_bad_secret(env):
    route = respx.post(ANSWER_URL)
    assert (
        telegram_webhook.handler(event(tap("watch:acme"), secret="wrong"), None)["statusCode"]
        == 403
    )
    assert route.call_count == 0
    assert AlertStore(env).watch_overrides() == set()


@respx.mock
def test_webhook_rejects_missing_secret(env):
    assert (
        telegram_webhook.handler(event(tap("watch:acme"), secret=None), None)["statusCode"] == 403
    )


@respx.mock
def test_webhook_rejects_other_chat(env):
    route = respx.post(ANSWER_URL)
    result = telegram_webhook.handler(event(tap("watch:acme", chat_id=99)), None)
    assert result["statusCode"] == 403
    assert route.call_count == 0
    assert AlertStore(env).watch_overrides() == set()


@respx.mock
def test_webhook_watch_adds_override(env):
    route = respx.post(ANSWER_URL).mock(return_value=httpx.Response(200, json={}))
    result = telegram_webhook.handler(event(tap("watch:acme")), None)
    assert result["statusCode"] == 200
    assert AlertStore(env).watch_overrides() == {"acme"}
    assert answered(route) == ["Watching acme"]


@respx.mock
def test_webhook_skip_records_skip(env):
    route = respx.post(ANSWER_URL).mock(return_value=httpx.Response(200, json={}))
    result = telegram_webhook.handler(event(tap("skip:0123456789abcdef")), None)
    assert result["statusCode"] == 200
    item = env.get_item(Key={"pk": "SKIP#0123456789abcdef", "sk": "SKIP"}).get("Item")
    assert item is not None
    assert answered(route) == ["Skipped"]


@respx.mock
def test_webhook_unknown_action(env):
    route = respx.post(ANSWER_URL).mock(return_value=httpx.Response(200, json={}))
    assert telegram_webhook.handler(event(tap("tailor:abc")), None)["statusCode"] == 200
    assert answered(route) == ["Unknown action"]


@respx.mock
def test_webhook_secret_header_name_is_case_insensitive(env):
    respx.post(ANSWER_URL).mock(return_value=httpx.Response(200, json={}))
    update = event(tap("watch:acme"), header="X-Telegram-Bot-Api-Secret-Token")
    assert telegram_webhook.handler(update, None)["statusCode"] == 200


@respx.mock
def test_webhook_reads_a_base64_body(env):
    respx.post(ANSWER_URL).mock(return_value=httpx.Response(200, json={}))
    result = telegram_webhook.handler(event(tap("watch:acme"), base64_body=True), None)
    assert result["statusCode"] == 200
    assert AlertStore(env).watch_overrides() == {"acme"}


@respx.mock
def test_webhook_ignores_updates_that_are_not_button_taps(env):
    route = respx.post(ANSWER_URL)
    update = {"update_id": 2, "message": {"message_id": 8, "chat": {"id": 42}, "text": "hi"}}
    assert telegram_webhook.handler(event(update), None)["statusCode"] == 200
    assert route.call_count == 0


@respx.mock
def test_webhook_rejects_a_body_that_is_not_json(env):
    bad = {"headers": {"x-telegram-bot-api-secret-token": SECRET}, "body": "{not json"}
    assert telegram_webhook.handler(bad, None)["statusCode"] == 400


@respx.mock
def test_tap_is_saved_even_if_answering_it_fails(env):
    respx.post(ANSWER_URL).mock(return_value=httpx.Response(500, json={}))
    assert telegram_webhook.handler(event(tap("watch:acme")), None)["statusCode"] == 200
    assert AlertStore(env).watch_overrides() == {"acme"}
