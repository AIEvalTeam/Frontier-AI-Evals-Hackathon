# Running on Valkyrie

These steps use your local Valkyrie login. Run them from the repo root.

## 0. Free local checks first

```bash
valk dataset check datasets/starter     # must print "follows the Harbor dataset standard"
TASK=datasets/starter/tasks/math-001 scripts/local_e2e.sh oracle   # expect reward 1
scripts/local_e2e.sh oracle             # word-frequency (default): expect reward 1.0
scripts/local_e2e.sh mock               # expect partial_credit 0.6 (the mock is deliberately naive)
```

Optional, costs a few model calls: test the real model locally without Modal.

```bash
cp .env.example .env                    # fill in MODEL_API_KEY; .env is git-ignored
set -a; source .env; set +a
scripts/local_e2e.sh real
```

## 1. Confirm your org setup

```bash
valk secret list                        # expect modal-credentials and modal-model-key
valk provider list                      # expect modal, set to modal-credentials
```

If the provider is missing: `valk provider set modal modal-credentials`.

## 2. Publish the dataset

```bash
valk dataset push cornell-hackathon/starter datasets/starter --tag v1
```

- Creates benchmark `cornell-hackathon` and dataset `starter` if missing.
- Each push is an immutable version. Unchanged tasks are not re-uploaded.

## 3. Run exactly one task

```bash
valk run start \
  --agent ./agents/baseline-agent \
  --dataset cornell-hackathon/starter@v1 \
  --model moonshotai/Kimi-K3.1-Pro \
  --provider modal \
  --task-ids math-001 \
  --concurrency 1 \
  --label baseline-smoke \
  --follow
```

- `./agents/baseline-agent` is a path, so your local copy runs. A bare name runs the published copy.
- `--task-ids math-001` runs only the cheapest task. Swap in `word-frequency` for a harder second run.
- `--concurrency 1` keeps one sandbox alive at a time.
- The agent defaults already set `base_url` and the `MODEL_API_KEY <- modal-model-key` secret mapping.
- To override: `-k max_steps 10` or `-s MODEL_API_KEY other-secret-name`.

## 4. Read the results

```bash
valk run list
valk run show <RUN_ID>
```

- Look for the task's reward (`reward`, `partial_credit`) and the grader's `details.json`.
- Download `agent_output.zip` for `trajectory.json` to see every model turn.

## Cost guardrails

- Keep `--task-ids` / `--task-range` small and `--concurrency 1` until the team agrees on a bigger run.
- `max_steps` (default 30) caps model calls per task. `[agent].timeout_sec = 600` caps wall-clock.
