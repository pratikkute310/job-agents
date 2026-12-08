"""Turn a list of careers links into the companies.csv the scanner reads.

Usage:
    uv run python scripts/build_companies.py INPUT.csv OUTPUT.csv

INPUT.csv columns: name,careers_url,cities,tier (optional: search); cities are ;-separated.
Companies on a platform we can't read yet are printed as "unsupported: NAME URL".
"""

import csv
import sys
from pathlib import Path

from jobagents.integrations.ats.detect import build_rows

COLUMNS = ["id", "name", "ats", "board", "cities", "tier", "search"]


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__, file=sys.stderr)
        return 2
    source, target = Path(argv[1]), Path(argv[2])
    with source.open(encoding="utf-8-sig", newline="") as f:  # utf-8-sig: CSVs saved by Excel
        rows = list(csv.DictReader(f))

    companies, unsupported = build_rows(rows)

    with target.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(COLUMNS)
        for c in companies:
            writer.writerow([c.id, c.name, c.ats, c.board, ";".join(c.cities), c.tier, c.search])
    for row in unsupported:
        print(f"unsupported: {row.get('name', '')} {row.get('careers_url', '')}", file=sys.stderr)
    print(
        f"wrote {len(companies)} companies to {target} ({len(unsupported)} unsupported)",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
