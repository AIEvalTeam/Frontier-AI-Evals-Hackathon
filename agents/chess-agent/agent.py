"""Minimal agent: send the task prompt to the model once and save the full response."""

import argparse
import json
import os
import sys
import urllib.request
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("prompt_path")
    parser.add_argument("answer_path")
    parser.add_argument("--model", required=True)
    parser.add_argument("--base-url", required=True)
    args = parser.parse_args()

    api_key = os.environ.get("MODEL_API_KEY")
    if not api_key:
        sys.exit("MODEL_API_KEY is not set")

    prompt = Path(args.prompt_path).read_text()
    request = urllib.request.Request(
        args.base_url.rstrip("/") + "/chat/completions",
        data=json.dumps({"model": args.model, "messages": [{"role": "user", "content": prompt}]}).encode(),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
    )
    with urllib.request.urlopen(request, timeout=540) as response:
        reply = json.load(response)["choices"][0]["message"]["content"] or ""

    Path(args.answer_path).write_text(reply)
    print(reply)


if __name__ == "__main__":
    main()
