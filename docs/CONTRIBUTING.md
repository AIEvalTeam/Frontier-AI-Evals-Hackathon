# Working as a team of four

## Suggested roles

| Role | Owns | First job |
| - | - | - |
| Task author A | `datasets/starter/tasks/` (half the tasks) | Write 2 new tasks with graders and reference solutions. |
| Task author B | `datasets/starter/tasks/` (other half) | Same, different category. |
| Agent owner | `agents/` | Improve `baseline-agent` (prompting, error handling) or add a second agent to compare. |
| Eval lead | `datasets/starter/metric.py`, `docs/`, runs | Run smoke tests, publish dataset versions, record results. |

## Branches and PRs

- Never push to `main`. Branch per change: `task/<name>`, `agent/<change>`, `docs/<topic>`.
- Open a PR, get one teammate's review, then merge.
- CI runs `valk dataset check` plus the oracle and mock simulations on every PR.

## Adding a task

1. Copy `datasets/starter/tasks/word-frequency/` to `datasets/starter/tasks/<new-task>/`.
2. Edit `instruction.md`. Say exactly which file the agent must produce.
3. In `task.toml`, set `[task].name = "cornell-hackathon/<new-task>"` and list the output files in `artifacts`.
4. Rewrite `tests/grade.py`. Write `/logs/verifier/reward.json` (numbers only) and `details.json`.
5. Write `solution/solve.sh`. It must score 1.0.
6. Check it locally:

```bash
valk dataset check datasets/starter
TASK=datasets/starter/tasks/<new-task> scripts/local_e2e.sh oracle
```

## Rules

- Never commit secrets. `.env`, `modal.json`, and `*.key` are git-ignored.
- Never put task answers or task-specific hints in an agent. The agent must stay generic.
- Keep the grader's hidden cases out of `instruction.md`. A visible example is fine.
- Any new image must be pinned: `docker buildx imagetools inspect python:3.12-slim` shows the digest.
