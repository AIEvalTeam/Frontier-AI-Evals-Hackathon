"""A fake OpenAI-compatible /v1/chat/completions server for free, offline agent testing.

It replays a fixed script of replies so you can watch the agent loop without spending
model credits. It does NOT know the benchmark answer: its solution is deliberately naive,
so the grader should award partial credit, not full marks.
"""

import json
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

SCRIPT = [
    "Let me look around first.\n\n```bash\npwd && ls -la && python3 --version\n```",
    "I'll write a first attempt.\n\n```bash\ncat > /app/solution.py <<'PY'\n"
    "def top_words(text, n):\n"
    "    counts = {}\n"
    "    for word in text.lower().split():\n"
    "        counts[word] = counts.get(word, 0) + 1\n"
    "    return sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:max(n, 0)]\n"
    "PY\n```",
    "Quick test.\n\n```bash\npython3 -c \"from solution import top_words; print(top_words('a b a', 2))\"\n```",
    "Done.\n\n```bash\necho TASK_COMPLETE\n```",
]


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        turn = sum(1 for message in request["messages"] if message["role"] == "assistant")
        reply = SCRIPT[min(turn, len(SCRIPT) - 1)]
        body = json.dumps({
            "choices": [{"message": {"role": "assistant", "content": reply}}],
            "usage": {
                "prompt_tokens": 100 * (turn + 1),
                "completion_tokens": 50,
                "total_tokens": 100 * (turn + 1) + 50,
            },
        }).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    print(f"mock LLM listening on http://0.0.0.0:{port}/v1", flush=True)
    HTTPServer(("0.0.0.0", port), Handler).serve_forever()
