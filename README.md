# Frontier-AI-Evals-Hackathon

Cornell Frontier AI Evals hackathon: we **evaluate** frontier models (no training) on tasks we write, using [Valkyrie](https://docs.valkyrie.vals.ai/) with Modal sandboxes.

## Repository layout

| Path | What it is | Who touches it |
| - | - | - |
| `datasets/starter/` | The benchmark: one folder per task, plus the dataset-level `metric.py` and `score_types.json` | Task authors |
| `datasets/starter/tasks/<task>/` | One task (`math-001`, `word-frequency`): `instruction.md` (question), `task.toml` (config), `tests/` (hidden grader), `solution/` (reference answer) | Task authors |
| `agents/baseline-agent/` | The agent Valkyrie installs into each sandbox (`contract.yaml` + `run_agent.py`) | Agent owner |
| `scripts/local_e2e.sh` | Free local Docker simulation of one Valkyrie task | Everyone |
| `scripts/mock_llm_server.py` | Fake model server for offline testing | Everyone |
| `docs/` | How it all works and how we collaborate | Everyone |

## Quick start

```bash
uv tool install valkyrie-cli                  # gives you `valk`
valk dataset check datasets/starter           # validate the dataset (offline)
scripts/local_e2e.sh oracle                   # grader sanity check: reference solution should score 1.0
scripts/local_e2e.sh mock                     # whole pipeline with a fake model: free, no network
```

Then follow [docs/RUNNING_ON_VALKYRIE.md](docs/RUNNING_ON_VALKYRIE.md) for the real single-task Modal run.

## Docs

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): what each piece does, with a walkthrough of one task's lifecycle.
- [docs/RUNNING_ON_VALKYRIE.md](docs/RUNNING_ON_VALKYRIE.md): commands to publish the dataset and run one task.
- [docs/CONTRIBUTING.md](docs/CONTRIBUTING.md): team roles, branching, and how to add a task.
- [docs/DATASET_VALIDATION.md](docs/DATASET_VALIDATION.md): every `valk dataset check` error we hit and its fix.
