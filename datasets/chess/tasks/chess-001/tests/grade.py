"""Grade the agent's answer: reward 1 if its last `MOVE: <san>` line is a correct move, else 0."""

import json
import re
import sys
from pathlib import Path

# The answer key lives only here, in the grader sandbox. The agent never sees it.
CORRECT_MOVES = ["Rd8#"]

MOVE_LINE = re.compile(r"^\s*MOVE:\s*(\S+)\s*$", re.IGNORECASE | re.MULTILINE)


def normalize(san):
    return san.strip().strip("`*.").rstrip("+#!?")


def main():
    answer_path, out_dir = Path(sys.argv[1]), Path(sys.argv[2])
    text = answer_path.read_text(errors="replace") if answer_path.exists() else ""
    matches = MOVE_LINE.findall(text)
    move = matches[-1] if matches else None
    correct = move is not None and normalize(move) in {normalize(m) for m in CORRECT_MOVES}
    reward = 1 if correct else 0

    (out_dir / "reward.json").write_text(json.dumps({"reward": reward}))
    (out_dir / "details.json").write_text(json.dumps({
        "status": "success",
        "scores": {"accuracy": {"value": float(reward)}},
        "metadata": {"parsed_move": move, "correct_moves": CORRECT_MOVES, "answer_found": answer_path.exists()},
    }))
    print(f"parsed_move={move} reward={reward}")


if __name__ == "__main__":
    main()
