"""Grade /app/solution.py (copied in from the agent's sandbox) with hidden test cases.

Writes /logs/verifier/reward.json (the score Valkyrie reads) and
/logs/verifier/details.json (per-case evidence for humans).
"""

import importlib.util
import json
import multiprocessing
from pathlib import Path

SOLUTION = Path("/app/solution.py")
OUT = Path("/logs/verifier")
TIMEOUT_SEC = 10

CASES = [
    ("The cat and the hat. THE END!", 2, [("the", 3), ("and", 1)]),
    ("b a c b a b", 3, [("b", 3), ("a", 2), ("c", 1)]),
    ("zebra apple mango", 2, [("apple", 1), ("mango", 1)]),
    ("Don't stop. don't STOP!", 5, [("don't", 2), ("stop", 2)]),
    ("one, two; three... two!", 10, [("two", 2), ("one", 1), ("three", 1)]),
    ("hello-world 123 hello_world", 2, [("hello", 2), ("world", 2)]),
    ("", 3, []),
    ("anything here", 0, []),
    ("x y z", -1, []),
]


def run_cases(queue):
    spec = importlib.util.spec_from_file_location("solution", SOLUTION)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    results = []
    for text, n, expected in CASES:
        try:
            got = [tuple(item) for item in module.top_words(text, n)]
            results.append({"input": [text, n], "passed": got == expected, "got": repr(got)[:200]})
        except Exception as error:
            results.append({"input": [text, n], "passed": False, "error": f"{type(error).__name__}: {error}"[:200]})
    queue.put(results)


def grade():
    if not SOLUTION.is_file():
        return [], "missing /app/solution.py"
    queue = multiprocessing.Queue()
    worker = multiprocessing.Process(target=run_cases, args=(queue,))
    worker.start()
    worker.join(TIMEOUT_SEC)
    if worker.is_alive():
        worker.kill()
        return [], f"timed out after {TIMEOUT_SEC}s"
    if worker.exitcode != 0 or queue.empty():
        return [], "solution.py failed to import"
    return queue.get(), None


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    cases, error = grade()
    passed = sum(case["passed"] for case in cases)
    fraction = passed / len(CASES)
    reward = {"reward": 1.0 if passed == len(CASES) else 0.0, "partial_credit": fraction}
    details = {
        "status": "success",
        "scores": {"accuracy": {"value": reward["reward"]}, "partial_credit": {"value": fraction}},
        "metadata": {"passed": passed, "total": len(CASES), "error": error, "cases": cases},
    }
    (OUT / "reward.json").write_text(json.dumps(reward))
    (OUT / "details.json").write_text(json.dumps(details, indent=2))
    print(f"passed {passed}/{len(CASES)}" + (f" ({error})" if error else ""))


if __name__ == "__main__":
    main()
