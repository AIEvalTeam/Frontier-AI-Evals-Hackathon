"""Minimal agent: send the task prompt to the model once and save the full response."""

import argparse
import json
import os
import sys
import urllib.request
from pathlib import Path


def load_messages(prompt_path):
    prompt = prompt_path.read_text()
    try:
        payload = json.loads(prompt)
    except json.JSONDecodeError:
        payload = None
    if isinstance(payload, dict) and "messages" in payload:
        return payload["messages"]
    return [{"role": "user", "content": prompt}]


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
    with urllib.request.urlopen(request, timeout=540) as response:
        reply = json.load(response)["choices"][0]["message"]["content"] or ""

    Path(args.answer_path).write_text(reply)


if __name__ == "__main__":
    main()
