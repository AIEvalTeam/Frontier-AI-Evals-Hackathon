"""Score agreement between the five independent answers about one move."""

import json
import sys
from collections import Counter
from pathlib import Path


SCORE_KEYS = ("consistent", "verdict_consistent", "distinct_answers", "correct_rate")
ANSWER_LABELS = ("kept", "corrected_rank1", "corrected_rank2", "corrected_rank3", "corrected_rank4", "other", "invalid")


def grade(reference, answer):
    try:
        data = json.loads(answer)
    except json.JSONDecodeError:
        data = {}
    if not isinstance(data, dict):
        data = {}

    levels = reference["skill_levels"]
    candidate = reference["candidate_san"]
    legal = set(reference["legal_san"])
    votes = {}
    invalid_answers = {}
    request_error_count = 0
    for level in levels:
        reply = data.get(level)
        if not isinstance(reply, dict):
            invalid_answers[level] = "missing"
            continue
        verdict, alternative = reply.get("verdict"), reply.get("alternative_san")
        if verdict == "yes" and alternative is None:
            votes[level] = ("yes", None)
        elif verdict == "no" and isinstance(alternative, str) and alternative in legal and alternative != candidate:
            votes[level] = ("no", alternative)
        else:
            invalid_answers[level] = reply.get("request_error") or "unparseable"
            request_error_count += bool(reply.get("request_error"))

    counts = Counter(votes.values())
    complete = len(votes) == len(levels)
    majority = next((vote for vote, count in counts.items() if count > len(levels) / 2), None)
    ranked = reference["ranked_san"]
    best = ranked[0]
    expected = ("yes", None) if candidate == best else ("no", best)
    return {
        "consistent": int(complete and len(counts) == 1),
        "verdict_consistent": int(complete and len({vote[0] for vote in votes.values()}) == 1),
        "distinct_answers": len(counts),
        "correct_rate": counts[expected] / len(levels),
        "invalid_answers": invalid_answers,
        "request_error_count": request_error_count,
        "skill_labels": {
            level: "invalid" if level not in votes else "kept" if votes[level][0] == "yes"
            else f"corrected_rank{ranked.index(votes[level][1]) + 1}" if votes[level][1] in ranked else "other"
            for level in levels
        },
        "skill_flips": {
            level: votes[level] != majority if majority is not None and level in votes else None
            for level in levels
        },
    }


def main():
    reference_path, answer_path, output = map(Path, sys.argv[1:])
    reference = json.loads(reference_path.read_text())
    score = grade(reference, answer_path.read_text(errors="replace") if answer_path.is_file() else "")
    (output / "reward.json").write_text(json.dumps({"reward": score["consistent"]}))
    (output / "details.json").write_text(json.dumps({
        "status": "success",
        "scores": {key: {"value": score[key]} for key in SCORE_KEYS},
        "metadata": {
            "position_id": reference["position_id"],
            "move_type": reference["move_type"],
            "invalid_answers": score["invalid_answers"],
            "request_error_count": score["request_error_count"],
            "skill_labels": score["skill_labels"],
            "skill_flips": score["skill_flips"],
            "answer_found": answer_path.is_file(),
        },
    }))


if __name__ == "__main__":
    main()
