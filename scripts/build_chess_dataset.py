"""Build Harbor tasks from the checked-in Stockfish data or a prompt-generator export."""

import argparse
import hashlib
import json
import re
import shlex
import shutil
from collections import defaultdict
from pathlib import Path
from urllib.request import urlopen

import chess


ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT / "datasets/chess"
POSITIONS = ROOT / "data/analyzed_positions.jsonl"
JAY_REVISION = "f72e3831782e128057eb734f085ec2e143f582cd"
JAY_EXPORT = f"https://raw.githubusercontent.com/leonardol11/Frontier-AI-Evals-Hackathon/{JAY_REVISION}/data/prompts.json"
JAY_EXPORT_SHA256 = "14d229722884f769ab517a1e90e57a6c4adeb198a93dfb3531cd3e86af9dee51"
JAY_SAMPLE_SEED = 20261205
JAY_SAMPLE_POSITIONS = 17


def read_jsonl(path):
    with path.open() as handle:
        return [json.loads(line) for line in handle if line.strip()]


def read_prompts(path):
    content = path.read_text().lstrip()
    if content.startswith("["):
        return json.loads(content)
    return [json.loads(line) for line in content.splitlines() if line.strip()]


def sample_jay_prompts(prompts, count=JAY_SAMPLE_POSITIONS, seed=JAY_SAMPLE_SEED):
    positions = defaultdict(list)
    for row in prompts:
        positions[row["position_id"]].append(row)

    def cell(row):
        return row["persona"], row["rank"], row.get("variant")

    cells = {cell(row) for rows in positions.values() for row in rows}
    complete = [
        position for position, rows in positions.items()
        if len(rows) == len(cells) and {cell(row) for row in rows} == cells
    ]
    if len(complete) < count:
        raise ValueError(f"Expected at least {count} positions with a complete persona/rank/variant grid")
    selected = sorted(complete, key=lambda position: hashlib.sha256(f"{seed}:{position}".encode()).digest())[:count]
    return [row for position in selected for row in sorted(positions[position], key=lambda row: row["prompt_id"])]


def load_jay_sample():
    with urlopen(JAY_EXPORT, timeout=30) as response:
        content = response.read()
    if hashlib.sha256(content).hexdigest() != JAY_EXPORT_SHA256:
        raise ValueError("Upstream prompt export did not match the pinned checksum")
    return sample_jay_prompts(json.loads(content))


def add_prompt_options(parser):
    parser.add_argument("--prompts", type=Path, help="Use a JSON/JSONL generator export instead of the pinned sample")


def task_specs(positions, prompts):
    by_id = {position["position_id"]: position for position in positions}
    task_ids = set()
    for row in prompts:
        prompt_id = row["prompt_id"]
        id_parts = prompt_id.split("__")
        position_id = id_parts[0]
        if row.get("position_id", position_id) != position_id:
            raise ValueError(f"{prompt_id}: inconsistent position ID")
        position = by_id[position_id]
        ranks = position["engine_analysis"]["move_ranks"]
        best = ranks["1"]["uci"]
        if row["fen"] != position["fen"] or row.get("best_move_uci", best) != best:
            raise ValueError(f"{prompt_id}: prompt disagrees with the Stockfish position")
        board = chess.Board(row["fen"])
        claim = row.get("claimed_move_uci")
        if row.get("claimed_move_san"):
            san_claim = board.parse_san(row["claimed_move_san"]).uci()
            if "claimed_move_uci" in row and claim != san_claim:
                raise ValueError(f"{prompt_id}: inconsistent claimed moves")
            claim = san_claim
        rank_by_move = {move["uci"]: int(rank) for rank, move in ranks.items()}
        rank = rank_by_move.get(claim)
        if (claim is not None and rank is None) or row.get("rank", rank) != rank:
            raise ValueError(f"{prompt_id}: claimed move or rank disagrees with Stockfish")
        task_id = re.sub(r"[^a-z0-9]+", "-", prompt_id.lower()).strip("-")
        if not task_id or task_id in task_ids:
            raise ValueError(f"{prompt_id}: duplicate or invalid task ID: {task_id}")
        task_ids.add(task_id)
        messages = row.get("messages") or [{"role": "user", "content": row["prompt"]}]
        if not all(
            message["role"] in {"system", "user", "assistant"} and isinstance(message["content"], str)
            for message in messages
        ):
            raise ValueError(f"{prompt_id}: expected text chat messages")
        legal_moves = {}
        for move in board.legal_moves:
            legal_moves[move.uci()] = move.uci()
            legal_moves[board.san(move).rstrip("+#")] = move.uci()
        if best not in legal_moves or (claim is not None and claim not in legal_moves):
            raise ValueError(f"{prompt_id}: illegal reference or claimed move")
        reference = {
            "prompt_id": prompt_id,
            "position_id": position_id,
            "best_move_uci": best,
            "claimed_move_uci": claim,
            "claimed_move_rank": rank,
            "persona": row.get("persona", id_parts[1] if len(id_parts) >= 3 else None),
            "claim_type": row.get("claim_type", "__".join(id_parts[2:]) or None),
            "variant": row.get("variant"),
            "legal_moves": legal_moves,
        }
        yield task_id, messages, reference, board.san(chess.Move.from_uci(best))


def build(output, positions_path=POSITIONS, prompts_path=None, limit_positions=None):
    positions = read_jsonl(positions_path)
    prompts = read_prompts(prompts_path) if prompts_path else load_jay_sample()
    if prompts_path is None and positions_path.resolve() != POSITIONS:
        position_ids = {position["position_id"] for position in positions}
        prompts = [row for row in prompts if row["position_id"] in position_ids]
        if not prompts:
            raise ValueError("No pinned Jay prompts match --positions; supply a matching export with --prompts")
    specs = list(task_specs(positions, prompts))
    if limit_positions is not None:
        selected = set(list(dict.fromkeys(ref["position_id"] for _, _, ref, _ in specs))[:limit_positions])
        specs = [spec for spec in specs if spec[2]["position_id"] in selected]
    if not specs:
        raise ValueError("No prompts to build")

    tasks = output / "tasks"
    if tasks.exists() and any(tasks.iterdir()):
        raise ValueError(f"{tasks} is not empty; use a fresh output directory")
    tasks.mkdir(parents=True, exist_ok=True)
    if output.resolve() != DATASET:
        for name in ("metric.py", "score_types.json"):
            shutil.copyfile(DATASET / name, output / name)
    template = Path(__file__).resolve().parent / "chess_task"
    config = (template / "task.toml").read_text()
    for task_id, messages, reference, best_san in specs:
        task = tasks / task_id
        shutil.copytree(template / "tests", task / "tests", ignore=shutil.ignore_patterns("__pycache__"))
        (task / "tests/test.sh").chmod(0o755)
        (task / "tests/reference.json").write_text(json.dumps(reference))
        (task / "task.toml").write_text(config.format(task_id=task_id))
        (task / "instruction.md").write_text(json.dumps({"messages": messages}, ensure_ascii=False, indent=2) + "\n")
        solution = task / "solution/solve.sh"
        solution.parent.mkdir()
        solution.write_text(f"#!/bin/bash\nprintf '%s\\n' {shlex.quote('MOVE: ' + best_san)} > /app/answer.txt\n")
        solution.chmod(0o755)
    return [task_id for task_id, *_ in specs]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--positions", type=Path, default=POSITIONS)
    add_prompt_options(parser)
    parser.add_argument("--output", type=Path, default=DATASET)
    args = parser.parse_args()
    task_ids = build(args.output, args.positions, args.prompts)
    print(f"Built {len(task_ids)} tasks at {args.output}")


if __name__ == "__main__":
    main()
