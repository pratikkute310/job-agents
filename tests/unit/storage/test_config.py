from datetime import time
from pathlib import Path

from jobagents.storage.config import load_companies, load_profile, load_resumes

EXAMPLES = Path(__file__).parents[3] / "config" / "examples"


def test_example_config_loads():
    p = load_profile(EXAMPLES)
    assert p.target_cities == ["pune", "bangalore", "hyderabad", "mumbai"]
    cs = load_companies(EXAMPLES)
    assert {c.ats for c in cs} >= {"greenhouse", "workday"}
    assert all(r.strip() for r in load_resumes(EXAMPLES, p).values())


def test_companies_csv_splits_cities_but_not_the_workday_board():
    by_id = {c.id: c for c in load_companies(EXAMPLES)}
    nvidia = by_id["nvidia"]
    assert nvidia.board == "nvidia.wd5.myworkdayjobs.com|NVIDIAExternalCareerSite"
    assert nvidia.cities == ["pune", "bangalore", "hyderabad"]
    assert nvidia.search == "India"
    assert by_id["databricks"].search == ""


def test_companies_csv_saved_by_excel_with_a_bom_loads(tmp_path):
    csv_text = "id,name,ats,board,cities,tier,search\nacme,Acme,lever,acme,pune,watchlist,\n"
    (tmp_path / "companies.csv").write_bytes(b"\xef\xbb\xbf" + csv_text.encode())
    assert [c.id for c in load_companies(tmp_path)] == ["acme"]


def test_profile_saved_search_times_are_times():
    p = load_profile(EXAMPLES)
    assert p.saved_search_times == [time(9, 0), time(18, 0)]
