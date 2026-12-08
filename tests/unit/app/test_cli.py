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
