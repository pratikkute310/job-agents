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
