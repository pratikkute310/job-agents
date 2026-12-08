import pytest

from jobagents.app.cli import main


def test_cli_help_lists_the_commands(capsys):
    with pytest.raises(SystemExit) as exit_:
        main(["--help"])
    assert exit_.value.code == 0
    out = capsys.readouterr().out
    assert all(cmd in out for cmd in ("run", "find", "db-upgrade"))


def test_cli_without_a_command_shows_usage(capsys):
    assert main([]) == 2
    assert "usage" in capsys.readouterr().out.lower()


def test_db_upgrade_migrates_the_configured_database(monkeypatch, tmp_path, capsys):
    calls: list[str] = []
    monkeypatch.setattr("jobagents.app.cli.upgrade_database", calls.append)
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@localhost:5433/x")
    assert main(["--env-file", str(tmp_path / "none.env"), "db-upgrade"]) == 0
    assert calls == ["postgresql+psycopg://u:p@localhost:5433/x"]
    assert "Database is up to date" in capsys.readouterr().out


def test_run_refuses_to_start_without_the_telegram_settings(monkeypatch, tmp_path, capsys):
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)
    calls: list[str] = []
    monkeypatch.setattr("jobagents.app.cli.upgrade_database", calls.append)
    assert main(["--env-file", str(tmp_path / "none.env"), "run"]) == 2
    assert "TELEGRAM_BOT_TOKEN" in capsys.readouterr().err
    assert calls == []


@pytest.fixture
def find_env(monkeypatch, tmp_path):
    """`find` with the database step stubbed; returns the args prefix and the calls seen."""
    monkeypatch.setattr("jobagents.app.cli.upgrade_database", lambda url: None)
    seen: list[tuple[str, bool]] = []
    return ["--env-file", str(tmp_path / "none.env"), "find"], seen


def test_find_prints_the_results_as_plain_text(find_env, monkeypatch, capsys):
    args, seen = find_env

    async def fake_find_text(settings, prompt: str, send: bool) -> str:
        seen.append((prompt, send))
        return '🔎 node · Pune\n1. <a href="https://e.com/1?a=1&amp;b=2">Backend &amp; Go</a>'

    monkeypatch.setattr("jobagents.app.cli._find_text", fake_find_text)
    assert main([*args, "node pune"]) == 0
    assert "1. Backend & Go (https://e.com/1?a=1&b=2)" in capsys.readouterr().out
    assert seen == [("node pune", False)]


def test_find_can_also_send_to_telegram(find_env, monkeypatch):
    args, seen = find_env
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "test-token")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "42")

    async def fake_find_text(settings, prompt: str, send: bool) -> str:
        seen.append((prompt, send))
        return "ok"

    monkeypatch.setattr("jobagents.app.cli._find_text", fake_find_text)
    assert main([*args, "--send", "node pune"]) == 0
    assert seen == [("node pune", True)]


@pytest.mark.parametrize(
    ("error", "code", "message"),
    [
        ("PromptNotUnderstood", 1, "Tell me what jobs you want"),
        ("ConfigError", 2, "Missing config/local/profile.yaml"),
        ("BudgetExceeded", 1, "Monthly AI budget reached"),
    ],
)
def test_find_explains_what_went_wrong(find_env, monkeypatch, capsys, error, code, message):
    from jobagents.app.wiring import ConfigError
    from jobagents.llm.client import BudgetExceeded
    from jobagents.search.prompt import PromptNotUnderstood

    errors = {
        "PromptNotUnderstood": PromptNotUnderstood("no role"),
        "ConfigError": ConfigError("Missing config/local/profile.yaml"),
        "BudgetExceeded": BudgetExceeded("at the $20.00 cap"),
    }
    args, _ = find_env

    async def failing(settings, prompt: str, send: bool) -> str:
        raise errors[error]

    monkeypatch.setattr("jobagents.app.cli._find_text", failing)
    assert main([*args, "hi"]) == code
    assert message in capsys.readouterr().err


def test_find_without_the_database(monkeypatch, tmp_path, capsys):
    from sqlalchemy.exc import OperationalError

    def down(url: str) -> None:
        raise OperationalError("connect", {}, Exception("refused"))

    monkeypatch.setattr("jobagents.app.cli.upgrade_database", down)
    assert main(["--env-file", str(tmp_path / "none.env"), "find", "node pune"]) == 1
    assert "docker compose up -d db" in capsys.readouterr().err


def test_run_with_missing_config_says_what_to_fix(monkeypatch, tmp_path, capsys):
    from jobagents.app.wiring import ConfigError

    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "test-token")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", "42")
    monkeypatch.setattr("jobagents.app.cli.upgrade_database", lambda url: None)

    async def no_config(settings) -> None:
        raise ConfigError("Missing config/local/profile.yaml")

    monkeypatch.setattr("jobagents.app.cli._serve", no_config)
    assert main(["--env-file", str(tmp_path / "none.env"), "run"]) == 2
    assert "Missing config/local/profile.yaml" in capsys.readouterr().err


def test_find_send_needs_the_telegram_settings(monkeypatch, tmp_path, capsys):
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.setattr("jobagents.app.cli.upgrade_database", lambda url: None)
    assert main(["--env-file", str(tmp_path / "none.env"), "find", "--send", "x"]) == 2
    assert "TELEGRAM_BOT_TOKEN" in capsys.readouterr().err


def test_find_reports_an_unexpected_failure_in_one_line(find_env, monkeypatch, capsys):
    args, _ = find_env

    async def failing(settings, prompt: str, send: bool) -> str:
        raise TypeError("Could not resolve authentication method")

    monkeypatch.setattr("jobagents.app.cli._find_text", failing)
    assert main([*args, "node pune"]) == 1
    err = capsys.readouterr().err
    assert "Search failed: TypeError: Could not resolve authentication method" in err
    assert "ANTHROPIC_API_KEY" in err
