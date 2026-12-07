"""Load the user's config (profile, companies, resumes) from a local folder or an S3 prefix.

Layout under the config root: profile.yaml, companies.csv, and the resume files that
profile.yaml's `resumes:` section points to.
"""

import csv
import io

import yaml

from jobagents.domain.models import Company
from jobagents.domain.profile import Profile
from jobagents.integrations.aws import read_text


def _join(root: str, relative: str) -> str:
    return f"{root.rstrip('/')}/{relative}"


def load_profile(config_uri: str) -> Profile:
    return Profile.model_validate(yaml.safe_load(read_text(_join(config_uri, "profile.yaml"))))


def load_companies(config_uri: str) -> list[Company]:
    """Columns: id,name,ats,board,cities,tier,search. `cities` is `;`-separated."""
    text = read_text(_join(config_uri, "companies.csv"))
    companies = []
    for row in csv.DictReader(io.StringIO(text)):
        fields = {key: (value or "").strip() for key, value in row.items()}
        cities = [c.strip() for c in fields.get("cities", "").split(";") if c.strip()]
        companies.append(Company.model_validate({**fields, "cities": cities}))
    return companies


def load_resumes(config_uri: str, profile: Profile) -> dict[str, str]:
    """Resume name -> plain text, for every resume listed in the profile."""
    return {name: read_text(_join(config_uri, path)) for name, path in profile.resumes.items()}
