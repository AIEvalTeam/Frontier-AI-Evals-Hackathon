#!/bin/sh
# Reference solution. Used only to sanity-check the grader, never shown to the agent.
set -eu
mkdir -p /app
cat > /app/solution.py <<'PY'
import re
from collections import Counter


def top_words(text: str, n: int) -> list[tuple[str, int]]:
    if n <= 0:
        return []
    counts = Counter(word.lower() for word in re.findall(r"[A-Za-z']+", text))
    return sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:n]
PY
