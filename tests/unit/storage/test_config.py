from datetime import time
from pathlib import Path

import boto3
from moto import mock_aws

from jobagents.storage.config import load_companies, load_profile, load_resumes

EXAMPLES = Path(__file__).parents[3] / "config" / "examples"


def test_example_config_loads():
    p = load_profile(str(EXAMPLES))
    assert p.target_cities == ["pune", "bangalore", "hyderabad"]
    cs = load_companies(str(EXAMPLES))
    assert {c.ats for c in cs} >= {"greenhouse", "workday"}
    assert all(r.strip() for r in load_resumes(str(EXAMPLES), p).values())


def test_companies_csv_splits_cities_but_not_the_workday_board():
    by_id = {c.id: c for c in load_companies(str(EXAMPLES))}
    nvidia = by_id["nvidia"]
    assert nvidia.board == "nvidia.wd5.myworkdayjobs.com|NVIDIAExternalCareerSite"
    assert nvidia.cities == ["pune", "bangalore", "hyderabad"]
    assert nvidia.search == "India"
    assert by_id["databricks"].search == ""


def test_companies_csv_saved_by_excel_with_a_bom_loads(tmp_path):
    csv_text = "id,name,ats,board,cities,tier,search\nacme,Acme,lever,acme,pune,watchlist,\n"
    (tmp_path / "companies.csv").write_bytes(b"\xef\xbb\xbf" + csv_text.encode())
    assert [c.id for c in load_companies(str(tmp_path))] == ["acme"]


def test_profile_quiet_hours_are_times():
    p = load_profile(str(EXAMPLES))
    assert (p.quiet_start, p.quiet_end) == (time(23, 0), time(7, 0))


@mock_aws
def test_config_loads_from_s3():
    s3 = boto3.client("s3", region_name="ap-south-1")
    s3.create_bucket(Bucket="cfg", CreateBucketConfiguration={"LocationConstraint": "ap-south-1"})
    s3.put_object(Bucket="cfg", Key="p/profile.yaml", Body=(EXAMPLES / "profile.yaml").read_bytes())
    assert load_profile("s3://cfg/p").my_years == 3
