# Architecture and evaluation lifecycle

An evaluation has three parts: a **dataset** (the exam), an **agent** (the student, driving a model), and a **run** (one exam session that Valkyrie schedules on Modal).

## The pieces

| Piece | File(s) | Role |
| - | - | - |
| Task instruction | `datasets/starter/tasks/word-frequency/instruction.md` | The only thing the model reads. |
| Task config | `.../task.toml` | Sandbox image, timeouts, network rules, which files to hand to the grader (`artifacts`). |
| Grader | `.../tests/Dockerfile`, `tests/test.sh`, `tests/grade.py` | Runs in a **separate** sandbox and writes `reward.json` + `details.json`. |
| Reference solution | `.../solution/solve.sh` | Proves the task is solvable and the grader is correct. Never given to the agent. |
| Dataset metric | `datasets/starter/metric.py` | Turns per-task rewards into one dataset score (mean of each reward key). |
| Score types | `datasets/starter/score_types.json` | Declares the score names the grader reports (`accuracy`, `partial_credit`). |
| Agent contract | `agents/baseline-agent/contract.yaml` | Tells Valkyrie how to install and start the agent, and which secret to inject. |
| Agent loop | `agents/baseline-agent/run_agent.py` | Calls the model, runs its shell commands, repeats. |

## Walkthrough: one task, start to finish

Command: `valk run start --agent ./agents/baseline-agent --dataset cornell-hackathon/starter --model moonshotai/Kimi-K3.1-Pro --provider modal --task-ids word-frequency`

1. **Schedule.** Your CLI uploads the agent folder to the Valkyrie Tracker (the server that runs the run). The Tracker picks task `word-frequency`.
2. **Agent sandbox.** The Tracker asks Modal (using org secret `modal-credentials`) for a container from the pinned image in `task.toml`. Working directory: `/app`.
3. **Install.** The agent folder is copied to `/bundle/baseline-agent/` and `install_cmd` (`sh setup.sh`) runs. It only checks that `python3` exists.
4. **Run.** `run_cmd` fills in placeholders, e.g. `{problem_statement_path}` becomes a file holding `instruction.md`, `{model}` becomes `moonshotai/Kimi-K3.1-Pro`. Org secret `modal-model-key` is set as env var `MODEL_API_KEY`.
5. **Agent loop** (inside `run_agent.py`):
   - Sends `[system prompt, instruction]` to `POST {base_url}/chat/completions`.
   - Kimi replies with reasoning + one ```` ```bash ```` block, e.g. `cat > /app/solution.py <<'PY' ...`.
   - The agent runs it, sends back `exit code: 0 + output`, and repeats.
   - It stops when Kimi runs `echo TASK_COMPLETE`, or after `max_steps` (30).
   - It writes `/logs/baseline-agent/trajectory.json` (every message) and `summary.json` (steps, tokens, time).
6. **Hand-off.** Valkyrie copies only the declared `artifacts` (`/app/solution.py`) out of the agent sandbox, saves the agent logs, and deletes the sandbox.
7. **Grading.** A fresh sandbox is built from `tests/Dockerfile` with **no network**. `/app/solution.py` is placed in it and `tests/test.sh` runs `grade.py`, which imports the solution and runs 10 hidden cases in a child process that never sees the expected answers.
8. **Scores.** `grade.py` writes `/logs/verifier/reward.json`, e.g. `{"reward": 0.0, "partial_credit": 0.6}`, and `details.json` (which cases failed). Valkyrie stores them on the run.
9. **Dataset score.** `metric.py` averages the reward maps of all tasks into `metric.json`.

## Why the grader is separate

- The agent can't read or edit the tests, because they never exist in its sandbox.
- Only declared files cross over, so leftover state (a cached answer, a tampered Python install) can't affect the grade.
- No network while grading means the result can't depend on outside services.

## Why images are pinned by digest

`python:3.12-slim` is a tag that changes over time. `python@sha256:5b5f...` names exact bytes, so a rerun next month grades identically.

## Two rewards, two questions

- `reward` (all 10 cases pass): "Did the model solve the task?"
- `partial_credit` (share of cases): "How close did it get?" Useful for spotting near misses.
