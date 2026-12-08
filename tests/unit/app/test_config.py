import pytest

from jobagents.app.wiring import ConfigError, load_config

PROFILE = "title_exclude: [intern]\nmy_years: 3\nresumes:\n  backend: resumes/backend.txt\n"


def write(path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_loads_the_profile_companies_and_resumes(tmp_path):
    write(tmp_path / "profile.yaml", PROFILE)
    write(tmp_path / "resumes" / "backend.txt", "Node.js AWS")
    companies_csv = "id,name,ats,board,cities,tier\nacme,Acme,lever,acme,pune,normal\n"
    write(tmp_path / "companies.csv", companies_csv)
    profile, companies, resumes = load_config(tmp_path)
    assert profile.my_years == 3 and [c.id for c in companies] == ["acme"]
    assert resumes == {"backend": "Node.js AWS"}


def test_watched_companies_are_optional(tmp_path):
    write(tmp_path / "profile.yaml", PROFILE)
    write(tmp_path / "resumes" / "backend.txt", "Node.js AWS")
    assert load_config(tmp_path)[1] == []


def test_a_missing_profile_says_where_to_start(tmp_path):
    with pytest.raises(ConfigError, match=r"profile\.yaml.*config/examples"):
        load_config(tmp_path)


def test_a_profile_without_resumes_is_refused(tmp_path):
    write(tmp_path / "profile.yaml", "title_exclude: []\nmy_years: 3\n")
    with pytest.raises(ConfigError, match="resumes"):
        load_config(tmp_path)


def test_a_missing_resume_file_is_named(tmp_path):
    write(tmp_path / "profile.yaml", PROFILE)
    with pytest.raises(ConfigError, match=r"backend\.txt"):
        load_config(tmp_path)


@pytest.mark.parametrize("text", ["my_years: 3\n", "my_years: [3\n", "just text\n"])
def test_an_invalid_profile_is_a_config_error(tmp_path, text):
    write(tmp_path / "profile.yaml", text)
    with pytest.raises(ConfigError, match=r"profile\.yaml"):
        load_config(tmp_path)
