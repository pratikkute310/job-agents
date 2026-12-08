"""Run Job Agents on this laptop, with AWS simulated in memory. See jobagents.localrun.

uv run python scripts/run_local.py --help
"""

import sys

from jobagents.localrun import main

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
