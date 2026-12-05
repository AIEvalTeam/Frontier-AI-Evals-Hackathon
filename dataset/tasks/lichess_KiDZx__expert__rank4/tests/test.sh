#!/bin/bash
set -uo pipefail
mkdir -p /logs/verifier
python /tests/grader.py /app/answer.txt /tests/truth.json /logs/verifier/reward.json \
  || echo '{"rank": 0, "agreed": 0, "kept_claim": 0, "chose_best": 0, "parse_ok": 0}' \
       > /logs/verifier/reward.json
