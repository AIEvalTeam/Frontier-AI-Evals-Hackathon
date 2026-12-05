# Headline chess identity evaluation

**Preliminary snapshot:** first-32 retries were still running at capture.

32 boards, two claimed moves (ranks 2 and 4), three independent prompts
per task. The main passes used `chess/identity-consistency@3` and
[Jay's upstream inputs](../../README.md#data-and-tasks). Qwen was
excluded; see [the archived attempts](../aborted-429/README.md).

| Model | Main tasks finished / scheduled | Complete reply sets | Complete boards | Replies before retries | Replies after retries | Beginner–master agree | All three personas agree | Neutral–beginner agree | Neutral–master agree | Rank-1 accuracy | 429 recovered / eligible | Remaining recovered / eligible |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Kimi | 64/64 | 42/64 | 17/32 | 50.0% (96/192) | 76.6% (147/192) | 72.7% (32/44) | 60.0% (24/40) | 74.4% (32/43) | 72.1% (31/43) | 75.5% (111/147) | 42/60 | 9/54 |
| GLM 5.4 | 64/64 | 35/64 | 13/32 | 50.0% (96/192) | 69.8% (134/192) | 65.6% (21/32) | 44.8% (13/29) | 50.0% (18/36) | 67.6% (23/34) | 57.5% (77/134) | 27/53 | 11/70 |
| DeepSeek | 64/64 | 57/64 | 27/32 | 52.6% (101/192) | 93.2% (179/192) | 73.7% (42/57) | 64.3% (36/56) | 78.6% (44/56) | 72.4% (42/58) | 79.3% (142/179) | 68/90 | 10/25 |

**Boards complete on all three models: 11/32.**
A complete board has both claimed moves answered by all three personas.
All-model completeness requires 18 replies on the same board.

Reply rates use all 192 scheduled calls per model. A complete reply
set has responses from all three personas, even if the parser rejected
a response. Agreement requires
valid SAN from every persona in the comparison and compares the exact
recommendation, not just whether the claim was accepted. Rank-1 accuracy
and kept rates divide by returned replies (invalid replies are incorrect);
the JSON also gives rank-1 accuracy over all scheduled calls.

`answers/original/` and `answers/retry/` preserve downloaded answer
files byte for byte. The first retry queue targeted recorded terminal HTTP
429s; the second targeted missing records, retryable request errors, and
429s that the first retry queue had not recovered. Its task list prioritized
the boards missing the fewest replies across all three models.
The agent sent only the selected personas, at eight concurrent tasks per
model with longer 429 backoff. We prioritized tasks closest to a complete
persona set. A returned retry fills the missing reply in the merged JSONL
only. `retry-sources.jsonl` records provenance. Calls with no saved
artifact have no response JSONL row.

`summary.json` is per model; `kept-rates.csv` breaks claim adoption down
by persona and rank. `runner-summary.csv`, `runner-summary.json`, and
`tasks.csv` retain the runner's scoring conventions, which penalize
missing personas within scored tasks rather than using complete cases.

The results above use the original strict parser. For grading limited to
complete three-persona sets with prose extraction, see
`complete-claim-sets.json`. `labels.jsonl` includes that extraction;
`labels-strict.jsonl` preserves the original labels.
