#!/usr/bin/env bash
# Simulate one Valkyrie task locally with Docker: agent sandbox -> copy artifacts -> separate grader.
#
#   scripts/local_e2e.sh mock     # fake model, free, offline (default)
#   scripts/local_e2e.sh oracle   # run the reference solution instead of the agent (grader sanity check)
#   scripts/local_e2e.sh real     # real model; needs MODEL_API_KEY and MODEL_BASE_URL in your shell
#
# Optional: TASK=datasets/starter/tasks/<task> (default: word-frequency)
set -euo pipefail

MODE="${1:-mock}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TASK="$ROOT/${TASK:-datasets/starter/tasks/word-frequency}"
AGENT="$ROOT/agents/baseline-agent"
MODEL="${MODEL:-moonshotai/Kimi-K3.1-Pro}"
OUT="$ROOT/runs/local-$(date +%Y%m%d-%H%M%S)"
IMAGE="$(sed -n 's/^docker_image *= *"\(.*\)"/\1/p' "$TASK/task.toml")"
ARTIFACTS="$(sed -n 's/^artifacts *= *\[\(.*\)\]/\1/p' "$TASK/task.toml" | tr -d '" ' | tr ',' ' ')"
WORKDIR="$(sed -n 's/^workdir *= *"\(.*\)"/\1/p' "$TASK/task.toml")"
mkdir -p "$OUT/artifacts" "$OUT/agent-logs" "$OUT/verifier"
CTR="e2e-agent-$$"
VERIFIER_IMAGE="e2e-verifier-$$"
ENV_IMAGE="e2e-env-$$"
echo "== task: $(basename "$TASK")  mode: $MODE  output: ${OUT#$ROOT/}"

MOCK_PID=""
cleanup() { [ -n "$MOCK_PID" ] && kill "$MOCK_PID" 2>/dev/null || true; docker rm -f "$CTR" >/dev/null 2>&1 || true; docker rmi -f "$VERIFIER_IMAGE" "$ENV_IMAGE" >/dev/null 2>&1 || true; }
trap cleanup EXIT

case "$MODE" in
  mock)
    python3 "$ROOT/scripts/mock_llm_server.py" 8765 >"$OUT/mock-llm.log" 2>&1 & MOCK_PID=$!
    sleep 1
    BASE_URL="http://host.docker.internal:8765/v1"; KEY="mock-key" ;;
  real)
    : "${MODEL_API_KEY:?export MODEL_API_KEY first (never commit it)}"
    : "${MODEL_BASE_URL:?export MODEL_BASE_URL first}"
    BASE_URL="$MODEL_BASE_URL"; KEY="$MODEL_API_KEY" ;;
  oracle) ;;
  *) echo "unknown mode: $MODE" >&2; exit 2 ;;
esac

if [ -z "$IMAGE" ]; then
  docker build -q -t "$ENV_IMAGE" "$TASK/environment" >/dev/null
  IMAGE="$ENV_IMAGE"
fi
echo "== 1/3 agent sandbox ($IMAGE)"
docker run -d --name "$CTR" --add-host host.docker.internal:host-gateway \
  -w "$WORKDIR" "$IMAGE" sleep infinity >/dev/null
docker exec "$CTR" mkdir -p "$WORKDIR" /bundle /logs
if [ "$MODE" = oracle ]; then
  docker cp "$TASK/solution" $CTR:/solution
  docker exec "$CTR" sh /solution/solve.sh
else
  docker cp "$AGENT" $CTR:/bundle/baseline-agent
  docker cp "$TASK/instruction.md" $CTR:/tmp/problem_statement.md
  docker exec -w /bundle/baseline-agent "$CTR" sh setup.sh
  docker exec -e MODEL_API_KEY="$KEY" "$CTR" python3 /bundle/baseline-agent/run_agent.py \
    /tmp/problem_statement.md --task-id "$(basename "$TASK")" --model "$MODEL" --base-url "$BASE_URL" \
    || echo "!! agent exited non-zero (grading anyway)"
  docker cp $CTR:/logs/baseline-agent/. "$OUT/agent-logs/" || true
fi

echo "== 2/3 copy declared artifacts out of the agent sandbox"
MOUNTS=()
for path in $ARTIFACTS; do
  mkdir -p "$OUT/artifacts$(dirname "$path")"
  if docker cp "$CTR:$path" "$OUT/artifacts$path" 2>/dev/null; then
    MOUNTS+=(-v "$OUT/artifacts$path:$path:ro")
  else
    echo "   (missing: $path)"
  fi
done
docker rm -f "$CTR" >/dev/null

echo "== 3/3 separate grader sandbox (no network, built from tests/Dockerfile)"
docker build -q -t "$VERIFIER_IMAGE" "$TASK/tests" >/dev/null
docker run --rm --network none ${MOUNTS[@]+"${MOUNTS[@]}"} -v "$OUT/verifier:/logs/verifier" \
  "$VERIFIER_IMAGE" sh /tests/test.sh

echo "== reward: $(cat "$OUT/verifier/reward.json")"
echo "== details: ${OUT#$ROOT/}/verifier/details.json   agent logs: ${OUT#$ROOT/}/agent-logs/"
