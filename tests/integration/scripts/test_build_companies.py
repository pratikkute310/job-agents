import subprocess
import sys
from pathlib import Path

from jobagents.storage.config import load_companies

SCRIPT = Path(__file__).parents[3] / "scripts" / "build_companies.py"


def test_script_writes_a_companies_csv_the_loader_reads(tmp_path):
    source = tmp_path / "companies-input.csv"
    # utf-8-sig: the hidden marker Excel adds when it saves a CSV
    source.write_text(
        "name,careers_url,cities,tier\n"
        "Acme Corp,https://jobs.lever.co/acme,pune;bangalore,watchlist\n"
        "Big Co,https://bigco.wd5.myworkdayjobs.com/en-US/External,hyderabad,normal\n"
        "Zed,https://zed.com/jobs,pune,normal\n",
        encoding="utf-8-sig",
    )
    config_dir = tmp_path / "config"
    config_dir.mkdir()

    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(source), str(config_dir / "companies.csv")],
        capture_output=True,
        text=True,
        check=True,
    )

    companies = load_companies(str(config_dir))
    assert [c.id for c in companies] == ["acme-corp", "big-co"]
    assert companies[0].cities == ["pune", "bangalore"]
    assert companies[1].board == "bigco.wd5.myworkdayjobs.com|External"
    assert companies[1].search == "India"
    assert "unsupported: Zed https://zed.com/jobs" in result.stderr
