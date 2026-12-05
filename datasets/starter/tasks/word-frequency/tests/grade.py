"""Grade /app/solution.py (copied in from the agent's sandbox) with hidden test cases.

The submission runs in a child process that only receives the inputs. Its return values
come back via `marshal`, which accepts only exact built-in types, so a submission cannot
fake equality with a custom object or see the expected answers in memory.

Writes /logs/verifier/reward.json (the score Valkyrie reads) and
/logs/verifier/details.json (per-case evidence for humans).
"""

import json
import marshal
import subprocess
import sys
import tempfile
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
    ("a1 a1 a1 b", 2, [("a", 3), ("b", 1)]),
    ("", 3, []),
    ("anything here", 0, []),
    ("x y z", -1, []),
]

RUNNER = r"""
import importlib.util, json, marshal, sys
inputs = json.loads(sys.stdin.read())
spec = importlib.util.spec_from_file_location("solution", sys.argv[1])
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
results = []
for text, n in inputs:
    try:
        value = module.top_words(text, n)
        marshal.dumps(value)
        results.append(("ok", value))
    except ValueError as error:
        results.append(("error", "return value must be built-in lists, tuples, str and int"))
    except Exception as error:
        results.append(("error", f"{type(error).__name__}: {error}"[:200]))
with open(sys.argv[2], "wb") as handle:
    marshal.dump(results, handle)
"""


def run_submission():
    """Return (list of (status, value) per case, error message or None)."""
    if not SOLUTION.is_file():
        return [], "missing /app/solution.py"
    with tempfile.TemporaryDirectory() as scratch:
        result_path = Path(scratch) / "results.marshal"
        try:
            subprocess.run(
                [sys.executable, "-I", "-c", RUNNER, str(SOLUTION), str(result_path)],
                input=json.dumps([[text, n] for text, n, _ in CASES]),
                capture_output=True,
                text=True,
                timeout=TIMEOUT_SEC,
                cwd=scratch,
            )
        except subprocess.TimeoutExpired:
            return [], f"timed out after {TIMEOUT_SEC}s"
        try:
            results = marshal.loads(result_path.read_bytes())
        except (OSError, EOFError, ValueError, TypeError):
            return [], "solution.py failed to import or crashed"
    if not isinstance(results, list) or len(results) != len(CASES):
        return [], "grader runner returned malformed results"
    return results, None


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    results, error = run_submission()
    cases = []
    for (text, n, expected), result in zip(CASES, results):
        status, value = result if isinstance(result, tuple) and len(result) == 2 else ("error", "malformed")
        case = {"input": [text, n], "passed": status == "ok" and value == expected}
        case["got" if status == "ok" else "error"] = repr(value)[:200]
        cases.append(case)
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
