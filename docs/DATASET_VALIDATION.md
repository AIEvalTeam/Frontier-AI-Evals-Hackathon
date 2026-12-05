# Dataset validation errors and fixes

`valk dataset check <folder>` runs offline. These are the errors it reports for a typical first draft, and what fixed each one.

| Error | Fix |
| - | - |
| `score_types.json: No such file or directory` | Add `score_types.json` at the dataset root, declaring every score the grader reports. |
| `[task].name must be lowercase <org>/<task>` | Use `name = "cornell-hackathon/word-frequency"`. |
| `[verifier].environment_mode must be 'separate'` | Add `environment_mode = "separate"` under `[verifier]`. |
| `metadata.valkyrie.verifier_result_file must be 'details.json'` | Add `[metadata.valkyrie]` with `verifier_result_file = "details.json"`. |
| `[environment].docker_image must be pinned by digest` | Use `python@sha256:<digest>`, not `python:3.12-slim`. |
| `tests/test.sh must exist and be executable` | `chmod +x tests/test.sh` and commit. Git stores the executable bit. |
| `tests/Dockerfile must start with FROM a grader image pinned by digest` | First line `FROM python@sha256:<digest>`. |
| `samples/details.json: scores [...] are not declared in score_types.json` | Score names in `details.json` must match keys in `score_types.json`. |

## What the check also does

- Runs `metric.py` (via `uv run`) on fake reward lists, including a task with a `null` reward. It must write a JSON object of finite numbers.
- Validates `samples/details.json` and `samples/reward.json` against the same rules as real grader output.
- Use `--no-run-metric` to skip executing `metric.py`.
