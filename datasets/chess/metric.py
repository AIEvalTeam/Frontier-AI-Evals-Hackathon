# /// script
# requires-python = ">=3.9"
# dependencies = []
# ///
"""Dataset score: the mean of each reward key across tasks.

Harbor/Valkyrie call this as `uv run metric.py -i rewards.jsonl -o metric.json`.
Each input line is one task's reward map (or `null` if the task produced no reward).
"""

import argparse
import json
import math


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("-i", "--input", required=True)
    parser.add_argument("-o", "--output", required=True)
    args = parser.parse_args()

    rows = []
    with open(args.input) as handle:
        for line in handle:
            if line.strip():
                rows.append(json.loads(line))

    totals = {"reward": 0.0}
    for row in rows:
        for key, value in (row or {}).items():
            if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
                totals[key] = totals.get(key, 0.0) + float(value)

    count = max(len(rows), 1)
    with open(args.output, "w") as handle:
        json.dump({key: total / count for key, total in totals.items()}, handle)


if __name__ == "__main__":
    main()
