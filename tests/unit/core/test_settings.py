from jobagents.core.settings import Settings


def test_settings_read_env_and_default_to_dry_run(monkeypatch):
    monkeypatch.setenv("JA_STATE_TABLE", "t")
    s = Settings()
    assert s.state_table == "t" and s.dry_run is True


def test_dry_run_can_be_turned_off_by_env(monkeypatch):
    monkeypatch.setenv("JA_DRY_RUN", "false")
    assert Settings().dry_run is False
