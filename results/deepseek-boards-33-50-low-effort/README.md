# DeepSeek extension: boards 33–50

All 108 calls use `reasoning_effort: "low"` (concurrency 8 tasks).
No replies from the earlier endpoint-default run are reused. The first-32
headline and the paused boards 33–64 archive are unchanged.

- Run: `7accdffa-2e37-4403-b112-647dcb6ac199` (`IN_PROGRESS`)
- Returned replies: **15/108**; complete claim sets: **5/36**; complete boards: **1/18**
- Beginner–master agreement: **3/5**; all three personas agree: **2/5**
- HTTP 429 attempts recorded in downloaded answers: **29**

`answers/` preserves the raw task answers. `responses.jsonl` uses Jay's
prompt IDs. `labels.jsonl` includes prose-tolerant grading,
`labels-strict.jsonl` preserves the strict labels, and
`complete-claim-sets.json` grades only sets with all three replies.
