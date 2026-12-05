#!/bin/bash
set -u
mkdir -p /logs/verifier

answer="$(tr -d '[:space:]' < /output/answer.txt 2>/dev/null || true)"
if [ "$answer" = "391" ]; then reward=1; else reward=0; fi

echo "{\"reward\": $reward, \"partial_credit\": $reward}" > /logs/verifier/reward.json
python3 - "$reward" "$answer" > /logs/verifier/details.json <<'PY'
import json, sys
reward, answer = float(sys.argv[1]), sys.argv[2]
print(json.dumps({
    "status": "success",
    "scores": {"accuracy": {"value": reward}, "partial_credit": {"value": reward}},
    "metadata": {"answer": answer[:100]},
}))
PY
echo "answer=${answer:-<missing>} reward=$reward"
