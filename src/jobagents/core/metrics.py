"""CloudWatch custom metrics via the Embedded Metric Format: one JSON line on stdout each.

Lambda ships stdout to CloudWatch Logs, which turns these lines into metrics (no API calls).
"""

import json
import time

from jobagents.core.settings import Settings

NAMESPACE = "JobAgents"


def emit(name: str, value: float, unit: str = "Seconds") -> None:
    line = {
        "_aws": {
            "Timestamp": int(time.time() * 1000),
            "CloudWatchMetrics": [
                {
                    "Namespace": NAMESPACE,
                    "Dimensions": [["env"]],
                    "Metrics": [{"Name": name, "Unit": unit}],
                }
            ],
        },
        "env": Settings().env,
        name: value,
    }
    print(json.dumps(line), flush=True)
