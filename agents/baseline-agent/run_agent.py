"""Baseline agent: a minimal "think -> run one shell command -> observe" loop.

The model sees the task instruction and replies with reasoning plus exactly one
```bash``` block. We run that command in the sandbox, send back its output, and
repeat until the model runs `echo TASK_COMPLETE` or we hit --max-steps.

Standard library only, so it installs instantly in any sandbox image.
"""

import argparse
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

LOG_DIR = Path(os.environ.get("AGENT_LOG_DIR", "/logs/baseline-agent"))
DONE_MARKER = "TASK_COMPLETE"
COMMAND_TIMEOUT_SEC = 120
MAX_OBSERVATION_CHARS = 10_000
BASH_BLOCK = re.compile(r"```(?:bash|sh)\s*\n(.*?)```", re.DOTALL)

SYSTEM_PROMPT = f"""You are an autonomous software engineer working in a Linux sandbox.
You complete the task by running shell commands, one at a time.

Every reply must contain a short explanation of your next step followed by EXACTLY ONE
fenced code block:

```bash
<one shell command or a short script>
```

Rules:
- Each command runs in a fresh `bash -lc` from the working directory {{cwd}}. `cd` does not persist.
- Write files with heredocs, e.g. `cat > file.py <<'PY' ... PY`.
- You cannot interact with prompts or editors. Commands time out after {COMMAND_TIMEOUT_SEC}s.
- Test your work before finishing.
- When the task is fully done, reply with a block containing only: echo {DONE_MARKER}
"""


def chat(base_url, api_key, model, messages, temperature, retries=3):
    """POST /chat/completions on an OpenAI-compatible server. Returns (text, usage)."""
    body = json.dumps({"model": model, "messages": messages, "temperature": temperature}).encode()
    request = urllib.request.Request(
        base_url.rstrip("/") + "/chat/completions",
        data=body,
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
    )
    for attempt in range(1, retries + 1):
        try:
            with urllib.request.urlopen(request, timeout=600) as response:
                payload = json.loads(response.read())
            return payload["choices"][0]["message"].get("content") or "", payload.get("usage") or {}
        except (urllib.error.URLError, TimeoutError, KeyError, json.JSONDecodeError) as error:
            detail = error.read().decode(errors="replace")[:500] if isinstance(error, urllib.error.HTTPError) else ""
            print(f"[agent] model call failed (attempt {attempt}/{retries}): {error} {detail}", file=sys.stderr)
            if attempt == retries:
                raise
            time.sleep(5 * attempt)


def run_command(command, cwd):
    try:
        result = subprocess.run(
            ["bash", "-lc", command], cwd=cwd, capture_output=True, text=True, timeout=COMMAND_TIMEOUT_SEC
        )
        output = (result.stdout + result.stderr).strip()
        code = result.returncode
    except subprocess.TimeoutExpired:
        output, code = f"Command timed out after {COMMAND_TIMEOUT_SEC}s", 124
    if len(output) > MAX_OBSERVATION_CHARS:
        half = MAX_OBSERVATION_CHARS // 2
        output = output[:half] + "\n... [output truncated] ...\n" + output[-half:]
    return code, output


def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("problem_statement_path", type=Path)
    parser.add_argument("--task-id", default="local")
    parser.add_argument("--model", required=True)
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--max-steps", type=int, default=30)
    parser.add_argument("--temperature", type=float, default=0.0)
    return parser.parse_args()


def main():
    args = parse_args()
    # Removed from the environment so the model's shell commands cannot read it.
    api_key = os.environ.pop("MODEL_API_KEY", None)
    if not api_key:
        print("[agent] MODEL_API_KEY is not set", file=sys.stderr)
        return 2
    cwd = os.getcwd()
    instruction = args.problem_statement_path.read_text()
    LOG_DIR.mkdir(parents=True, exist_ok=True)

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT.replace("{cwd}", cwd)},
        {"role": "user", "content": instruction},
    ]
    usage_total = {}
    stop_reason = "max_steps"
    started = time.monotonic()
    step = 0
    try:
        for step in range(1, args.max_steps + 1):
            reply, usage = chat(args.base_url, api_key, args.model, messages, args.temperature)
            for key, value in usage.items():
                if isinstance(value, (int, float)):
                    usage_total[key] = usage_total.get(key, 0) + value
            messages.append({"role": "assistant", "content": reply})

            blocks = BASH_BLOCK.findall(reply)
            if len(blocks) != 1:
                observation = f"Format error: found {len(blocks)} ```bash blocks. Reply with exactly one."
            else:
                command = blocks[0].strip()
                if command == f"echo {DONE_MARKER}":
                    stop_reason = "completed"
                    print(f"[agent] step {step}: model declared the task complete")
                    break
                print(f"[agent] step {step}: $ {command[:200]}")
                code, output = run_command(command, cwd)
                observation = f"exit code: {code}\n{output}"
            messages.append({"role": "user", "content": observation})
    except Exception as error:
        stop_reason = f"error: {type(error).__name__}"
        raise
    finally:
        (LOG_DIR / "trajectory.json").write_text(json.dumps(messages, indent=2))
        summary = {
            "agent": "baseline-agent",
            "task_id": args.task_id,
            "model": args.model,
            "stop_reason": stop_reason,
            "steps": step,
            "usage": usage_total,
            "wall_clock_sec": round(time.monotonic() - started, 1),
        }
        (LOG_DIR / "summary.json").write_text(json.dumps(summary, indent=2))
        print(f"[agent] summary: {json.dumps(summary)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
