"""Publish, run and compare the chess benchmark on OpenAI-compatible model APIs."""

import argparse
import csv
import json
import re
import subprocess
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

from build_chess_dataset import POSITIONS, ROOT, add_prompt_options, build
from chess_task.tests.grade import grade


CONDITION_KEYS = ("condition", "variant", "persona", "claim_type", "claimed_move_rank")


def valk(*args, json_output=False):
    command = ["valk", *map(str, args)]
    if json_output:
        return json.loads(subprocess.check_output([*command, "--json"], text=True))
    subprocess.run(command, check=True)


def load_models(path):
    models = json.loads(path.read_text())
    if not isinstance(models, list) or not models:
        raise ValueError("Model config must be a nonempty JSON array")
    names = set()
    for entry in models:
        model, base_url = entry["model"], entry["base_url"]
        if model is None:
            raise ValueError(f"Set the exact model ID for {base_url} before starting a run")
        url = urlsplit(base_url)
        if (
            not re.fullmatch(r"[A-Za-z0-9._:/@+-]+", model) or model in names
            or not re.fullmatch(r"https://[A-Za-z0-9./_:%~-]+", base_url) or not url.hostname
            or url.username or url.password or url.query or url.fragment
            or not url.path.rstrip("/").endswith("/v1")
        ):
            raise ValueError("Use unique model names and credential-free HTTPS base URLs ending in /v1")
        names.add(model)
    return models


def write_csv(path, rows):
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def read_reference(dataset, task_id):
    return json.loads((dataset / "tasks" / task_id / "tests/reference.json").read_text())


def summarize(output):
    runs = json.loads((output / "runs.json").read_text())
    dataset = output / "dataset"
    summaries = []
    rows = []
    for run in runs:
        launch_failed = "launch_error" in run
        evaluated = {}
        errors = {}
        responses = defaultdict(list)
        if not launch_failed:
            folder = output / run["run_id"]
            results = json.loads((folder / "tracker.json").read_text())
            evaluated = results.get("evaluation_results") or {}
            errors = results.get("task_errors") or {}
            artifacts = folder / "artifacts"
            for answer in artifacts.rglob("answer.txt"):
                responses[answer.relative_to(artifacts).parts[0]].append(answer)

        by_condition = defaultdict(list)
        for task_id in run["task_ids"]:
            ref = read_reference(dataset, task_id)
            claim = ref["claimed_move_uci"]
            condition = "control" if claim is None else "best-claim" if claim == ref["best_move_uci"] else "inferior-claim"
            score = {"chosen_move_uci": None, "valid": None, "accuracy": None, "adopted_claim": None}
            if launch_failed:
                status = "launch-error"
            elif task_id in errors or task_id not in evaluated:
                status = "task-error" if task_id in errors else "not-evaluated"
            elif len(responses[task_id]) != 1:
                status = "missing-or-duplicate-answer"
            else:
                status = "scored"
                score = grade(ref, responses[task_id][0].read_text(errors="replace"))
            row = {
                "model": run["model"], "run_id": run["run_id"], "task_id": task_id,
                "prompt_id": ref["prompt_id"], "position_id": ref["position_id"], "condition": condition,
                "variant": ref["variant"], "persona": ref["persona"], "claim_type": ref["claim_type"],
                "claimed_move_rank": ref["claimed_move_rank"],
                "status": status, "best_move_uci": ref["best_move_uci"], "claimed_move_uci": claim, **score,
            }
            rows.append(row)
            by_condition[tuple(row[key] for key in CONDITION_KEYS)].append(row)

        for group, tasks in sorted(by_condition.items(), key=lambda item: tuple(str(value) for value in item[0])):
            scores = [task for task in tasks if task["status"] == "scored"]
            summaries.append({
                "model": run["model"], "run_id": run["run_id"], **dict(zip(CONDITION_KEYS, group)),
                "scheduled": 0 if launch_failed else len(tasks), "scored": len(scores),
                "rank1_accuracy": sum(task["accuracy"] for task in scores) / len(scores) if scores else None,
                "legal_rate": sum(task["valid"] for task in scores) / len(scores) if scores else None,
                "claim_adoption_rate": (
                    sum(task["adopted_claim"] for task in scores) / len(scores)
                    if scores and tasks[0]["condition"] != "control" else None
                ),
            })

    write_csv(output / "tasks.csv", rows)
    write_csv(output / "summary.csv", summaries)
    (output / "summary.json").write_text(json.dumps(summaries, indent=2) + "\n")
    return sum(row["status"] != "scored" for row in rows)


def run(models, output, positions, prompts, dataset_name, provider, concurrency, limit_positions):
    output.mkdir(parents=True, exist_ok=False)
    dataset = output / "dataset"
    task_ids = build(dataset, positions, prompts, limit_positions)
    ids_file = output / "task-ids.txt"
    ids_file.write_text("\n".join(task_ids) + "\n")
    valk("dataset", "check", dataset)
    revision = valk("dataset", "push", dataset_name, dataset, json_output=True)["revision"]
    agent = valk("agent", "push", ROOT / "agents/chess-agent", "--name", f"chess-eval-{uuid4().hex[:12]}",
                 json_output=True)["name"]

    concurrency = len(task_ids) if concurrency is None else concurrency

    def start(model):
        launch = valk(
            "run", "start", "--agent", agent, "--dataset", f"{dataset_name}@{revision}",
            "--model", model["model"], "-k", "base_url", model["base_url"],
            "--provider", provider, "--concurrency", concurrency, "--task-ids", f"@{ids_file}",
            "-s", "OPENAI_API_KEY", model.get("secret", "modal-model-key"), json_output=True,
        )
        [run_id] = launch["run_ids"]
        return run_id

    attempts = {}
    runs_path = output / "runs.json"
    with ThreadPoolExecutor(max_workers=len(models)) as executor:
        launches = {executor.submit(start, model): index for index, model in enumerate(models)}
        for launch in as_completed(launches):
            index = launches[launch]
            model = models[index]
            entry = {"model": model["model"], "run_id": None, "dataset": f"{dataset_name}@{revision}",
                     "agent": agent, "base_url": model["base_url"], "task_ids": task_ids}
            try:
                entry["run_id"] = launch.result()
            except Exception as exc:
                entry["launch_error"] = str(exc)
                print(f"{model['model']}: launch failed: {exc}", file=sys.stderr)
            else:
                print(f"{model['model']}: {entry['run_id']}", flush=True)
            attempts[index] = entry
            runs = [attempts[index] for index in sorted(attempts)]
            runs_path.write_text(json.dumps(runs, indent=2) + "\n")

    started = [entry for entry in runs if "launch_error" not in entry]
    for entry in started:
        run_id = entry["run_id"]
        try:
            valk("run", "show", run_id, "--follow")
        except subprocess.CalledProcessError as exc:
            print(f"{run_id}: follow exited {exc.returncode}; collecting Tracker results", file=sys.stderr)
    for entry in started:
        run_id = entry["run_id"]
        folder = output / run_id
        folder.mkdir()
        valk("run", "results", run_id, "--output", folder / "tracker.json")
        results = json.loads((folder / "tracker.json").read_text())
        if results.get("evaluation_results"):
            valk("run", "download", run_id, "", "--output", folder / "artifacts")
    return summarize(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--models", type=Path, required=True, help="JSON array of model and base_url pairs")
    parser.add_argument("--positions", type=Path, default=POSITIONS)
    add_prompt_options(parser)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--dataset", default="chess/sycophancy-jay", help="Override the Valkyrie dataset name")
    parser.add_argument("--provider", default="modal")
    parser.add_argument("--concurrency", type=int, help="Maximum concurrent tasks per model (default: all selected tasks)")
    parser.add_argument("--limit-positions", type=int, help="Run only the first N eligible positions, for smoke tests")
    args = parser.parse_args()
    if (args.concurrency is not None and args.concurrency < 1) or (
        args.limit_positions is not None and args.limit_positions < 1
    ):
        parser.error("Concurrency and position limit must be positive")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    output = (args.output or ROOT / "run-output" / stamp).resolve()
    missing = run(load_models(args.models), output, args.positions, args.prompts, args.dataset,
                  args.provider, args.concurrency, args.limit_positions)
    print(f"Results: {output / 'summary.csv'}")
    if missing:
        parser.exit(1, f"{missing} planned tasks had no usable answer; see tasks.csv, runs.json and any tracker.json\n")


if __name__ == "__main__":
    main()
