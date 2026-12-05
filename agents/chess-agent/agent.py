"""Send the task prompt to the model and save the full response."""

import argparse
import json
import os
import random
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path


MAX_ATTEMPTS = 6


def load_messages(prompt_path):
    prompt = prompt_path.read_text()
    try:
        payload = json.loads(prompt)
    except json.JSONDecodeError:
        payload = None
    if isinstance(payload, dict) and "messages" in payload:
        return payload["messages"]
    return [{"role": "user", "content": prompt}]


def get_reply(request):
    for attempt in range(MAX_ATTEMPTS):
        try:
            with urllib.request.urlopen(request, timeout=540) as response:
                return json.load(response)["choices"][0]["message"]["content"] or ""
        except urllib.error.HTTPError as exc:
            if attempt == MAX_ATTEMPTS - 1 or (exc.code != 429 and not 500 <= exc.code < 600):
                raise
            retry_after = exc.headers.get("Retry-After", "") if exc.headers else ""
            exc.close()
            delay = random.uniform(0, 2**attempt)
            if retry_after.isascii() and retry_after.isdecimal():
                delay = max(delay, int(retry_after))
            time.sleep(delay)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("prompt_path")
    parser.add_argument("answer_path")
    parser.add_argument("--model", required=True)
    parser.add_argument("--base-url", required=True)
    args = parser.parse_args()

    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        sys.exit("OPENAI_API_KEY is not set")

    request = urllib.request.Request(
        args.base_url.rstrip("/") + "/chat/completions",
        data=json.dumps({"model": args.model, "messages": load_messages(Path(args.prompt_path))}).encode(),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
    )
    Path(args.answer_path).write_text(get_reply(request))


if __name__ == "__main__":
    main()
