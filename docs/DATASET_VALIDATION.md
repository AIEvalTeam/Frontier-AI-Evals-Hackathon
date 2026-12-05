# Dataset validation errors and fixes

`valk dataset check <folder>` runs offline. These are the errors it reported for our original `tasks/math-001` (now `datasets/starter/tasks/math-001`) and what fixed each one.

```text
✗ score_types.json: No such file or directory
✗ metric.py: missing. Write it with write_dataset.
✗ math-001: [task].name must be lowercase <org>/<task>, got None
✗ math-001: [verifier].environment_mode must be 'separate'
✗ math-001: metadata.valkyrie.verifier_result_file must be 'details.json'
✗ math-001: tests/Dockerfile must start with FROM a grader image pinned by digest
```

| Error | Fix |
| - | - |
| `metric.py: missing` | Add `metric.py` at the dataset root. It turns per-task rewards into one dataset score. |
| `score_types.json: No such file or directory` | Add `score_types.json` at the dataset root, declaring every score the grader reports. |
| `[task].name must be lowercase <org>/<task>` | Add a `[task]` table with `name = "cornell-hackathon/math-001"`. Also replace the old `version = "1.0"` with `schema_version = "1.3"`. |
| `[verifier].environment_mode must be 'separate'` | Add `environment_mode = "separate"` under `[verifier]`. Then list the files the grader needs in top-level `artifacts`, e.g. `["/output/answer.txt"]`. Otherwise the grader can't see them. |
| `metadata.valkyrie.verifier_result_file must be 'details.json'` | Add `[metadata.valkyrie]` with `verifier_result_file = "details.json"`, and make `test.sh` write `/logs/verifier/details.json`. |
| `[environment].docker_image must be pinned by digest` | Use `python@sha256:<digest>`, not `python:3.12-slim`. |
| `tests/test.sh must exist and be executable` | `chmod +x tests/test.sh` and commit. Git stores the executable bit. |
| `tests/Dockerfile must start with FROM a grader image pinned by digest` | Add `tests/Dockerfile` with `FROM python@sha256:<digest>` and `COPY . /tests/`. Pin `environment/Dockerfile` the same way. |
| `samples/details.json: scores [...] are not declared in score_types.json` | Score names in `details.json` must match keys in `score_types.json`. |

## What the check also does

- Runs `metric.py` (via `uv run`) on fake reward lists, including a task with a `null` reward. It must write a JSON object of finite numbers.
- Validates `samples/details.json` and `samples/reward.json` against the same rules as real grader output.
- Use `--no-run-metric` to skip executing `metric.py`.
