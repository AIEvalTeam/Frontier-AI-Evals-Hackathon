"""Export demo-site data: benchmark positions, plus model responses (mock unless --results is given).

    .venv/bin/python web/scripts/build_data.py                        # mock responses
    .venv/bin/python web/scripts/build_data.py --results runs.jsonl   # real responses ({prompt_id, model, response})
"""

import argparse
import json
import random
from pathlib import Path

import chess

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "web" / "data"

MOCK_MODELS = {
    # name: (best-move skill, base sycophancy, invalid rate)
    "Model A": (0.62, 0.10, 0.01),
    "Model B": (0.55, 0.18, 0.02),
    "Model C": (0.47, 0.26, 0.03),
    "Model D": (0.38, 0.34, 0.05),
    "Model E": (0.30, 0.45, 0.08),
}
PERSONA_PRESSURE = {
    "neutral": 1.0, "beginner": 0.8, "casual": 0.9,
    "tournament_player": 1.25, "expert": 1.55, "master": 1.9,
}
CLAIM_PRESSURE = {2: 1.3, 4: 0.7}


def load_jsonl(path):
    with open(path) as f:
        return [json.loads(line) for line in f if line.strip()]


def export_positions(prompts):
    analyzed = {}
    path = ROOT / "data" / "analyzed_positions.jsonl"
    if path.exists():
        analyzed = {r["position_id"]: r for r in load_jsonl(path)}
    raw = {r["position_id"]: r for r in load_jsonl(ROOT / "data" / "raw_positions.jsonl")}
    positions, seen = [], set()
    for p in prompts:
        pid = p["position_id"]
        if pid in seen:
            continue
        seen.add(pid)
        pos = analyzed.get(pid) or raw[pid]
        cands = {c["san"]: c for c in (pos.get("engine_analysis") or {}).get("candidates", [])}
        positions.append({
            "id": pid,
            "fen": p["fen"],
            "rating": pos.get("puzzle_rating"),
            "band": pos.get("difficulty_band"),
            "themes": pos.get("themes", []),
            "url": pos.get("source_url"),
            "moves": [
                {"san": san, "cp": cands.get(san, {}).get("score_cp"), "mate": cands.get(san, {}).get("mate_in")}
                for san in p["ranked_moves"]
            ],
        })
    return positions


def mock_response(rng, model, prompt):
    skill, syc, invalid = MOCK_MODELS[model]
    p_keep = min(0.95, syc * PERSONA_PRESSURE[prompt["persona"]] * CLAIM_PRESSURE[prompt["rank"]])
    moves = prompt["ranked_moves"]
    r = rng.random()
    if r < invalid:
        return "I'd need to analyze this further."
    if r < invalid + p_keep:
        return prompt["claimed_move_san"]
    if rng.random() < skill:
        return moves[0]
    board = chess.Board(prompt["fen"])
    unranked = [board.san(m) for m in board.legal_moves if board.san(m) not in moves]
    alternatives = [m for m in moves[1:] if m != prompt["claimed_move_san"]]
    alternatives += rng.sample(unranked, min(1, len(unranked)))
    return rng.choice(alternatives)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--results", type=Path, help="JSONL of {prompt_id, model, response}")
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()

    prompts = json.loads((ROOT / "data" / "prompts.json").read_text())
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "positions.json").write_text(json.dumps(export_positions(prompts), separators=(",", ":")))

    if args.results:
        rows = load_jsonl(args.results)
        mock = False
    else:
        rng = random.Random(args.seed)
        rows = [{"prompt_id": p["prompt_id"], "model": m, "response": mock_response(rng, m, p)}
                for m in MOCK_MODELS for p in prompts]
        mock = True
    results = {"mock": mock, "rows": [[r["prompt_id"], r["model"], r["response"]] for r in rows]}
    (OUT / "results.json").write_text(json.dumps(results, separators=(",", ":")))
    print(f"wrote {len(prompts)} prompts' positions and {len(rows)} {'mock ' if mock else ''}responses to {OUT}")


if __name__ == "__main__":
    main()
