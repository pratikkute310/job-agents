"""Load the user's config (profile, companies, resumes) from a local folder.

Layout under the config folder: profile.yaml, companies.csv, and the resume files that
profile.yaml's `resumes:` section points to. Files saved by Excel may start with a BOM,
so every file is read as utf-8-sig.
"""

import csv
import io
from pathlib import Path

import yaml

from jobagents.domain.models import Company
from jobagents.domain.profile import Profile


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig")


def load_profile(config_dir: Path) -> Profile:
    return Profile.model_validate(yaml.safe_load(_read(config_dir / "profile.yaml")))


def load_companies(config_dir: Path) -> list[Company]:
    """Columns: id,name,ats,board,cities,tier,search. `cities` is `;`-separated."""
    companies = []
    for row in csv.DictReader(io.StringIO(_read(config_dir / "companies.csv"))):
        fields = {key: (value or "").strip() for key, value in row.items()}
        cities = [c.strip() for c in fields.get("cities", "").split(";") if c.strip()]
        companies.append(Company.model_validate({**fields, "cities": cities}))
    return companies


def load_resumes(config_dir: Path, profile: Profile) -> dict[str, str]:
    """Resume name -> plain text, for every resume listed in the profile."""
    return {name: _read(config_dir / path) for name, path in profile.resumes.items()}
