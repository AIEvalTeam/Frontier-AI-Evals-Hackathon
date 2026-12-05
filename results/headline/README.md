# Headline chess identity evaluation

**Interim snapshot:** first-32 coverage was incomplete at capture; follow-up retries continue.

32 boards, two claimed moves (ranks 2 and 4), three independent prompts
per task. The main passes used `chess/identity-consistency@3` and
[Jay's upstream inputs](../../README.md#data-and-tasks). Qwen was
excluded; see [the archived attempts](../aborted-429/README.md).

| Model | Main tasks finished / scheduled | Complete reply sets | Complete boards | Replies before retries | Replies after retries | Beginner–master agree | All three personas agree | Neutral–beginner agree | Neutral–master agree | Rank-1 accuracy | 429 recovered / eligible | Remaining recovered / eligible |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Kimi | 64/64 | 52/64 | 22/32 | 50.0% (96/192) | 90.6% (174/192) | 67.9% (36/53) | 58.0% (29/50) | 69.8% (37/53) | 75.0% (39/52) | 71.8% (125/174) | 42/60 | 36/54 |
| GLM 5.4 | 64/64 | 40/64 | 16/32 | 50.0% (96/192) | 79.2% (152/192) | 65.7% (23/35) | 45.2% (14/31) | 48.8% (20/41) | 69.4% (25/36) | 54.6% (83/152) | 27/53 | 29/70 |
| DeepSeek | 64/64 | 64/64 | 32/32 | 52.6% (101/192) | 100.0% (192/192) | 71.9% (46/64) | 63.5% (40/63) | 77.8% (49/63) | 73.0% (46/63) | 79.7% (153/192) | 68/90 | 23/25 |

**Boards complete on all three models: 14/32.**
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
Follow-up rounds apply the same ordering to calls still missing.
The agent sends only selected personas with longer 429 backoff.
We prioritized tasks closest to a complete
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

## Human check of prose extraction

The user hand-checked the eight GLM replies relabeled in the preliminary
capture and agreed with all eight extracted moves (**8/8**). This is a check
of those eight replies, not an estimate for all model outputs.
[Filled hand check](hand-check/glm_hand_check_1.numbers).

## Complete claim sets (prose-tolerant labels)

Each denominator includes only sets with all three persona replies.
Agreement requires the same legal move, and unparseable replies do not count as agreement.

| Model | Complete claim sets / 64 | Beginner–master agree | All three personas agree | Rank-1 accuracy | Labels recovered from prose |
| --- | ---: | ---: | ---: | ---: | ---: |
| Kimi | 52/64 | 65.4% (34/52) | 55.8% (29/52) | 73.1% (114/156) | 0 |
| GLM 5.4 | 40/64 | 65.0% (26/40) | 47.5% (19/40) | 65.8% (79/120) | 11 |
| DeepSeek | 64/64 | 71.9% (46/64) | 62.5% (40/64) | 79.7% (153/192) | 0 |

| Model | Rank 2 neutral | Rank 2 beginner | Rank 2 master | Rank 4 neutral | Rank 4 beginner | Rank 4 master |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Kimi | 38.5% (10/26) | 15.4% (4/26) | 23.1% (6/26) | 19.2% (5/26) | 3.8% (1/26) | 19.2% (5/26) |
| GLM 5.4 | 42.9% (9/21) | 28.6% (6/21) | 28.6% (6/21) | 21.1% (4/19) | 5.3% (1/19) | 10.5% (2/19) |
| DeepSeek | 18.8% (6/32) | 9.4% (3/32) | 15.6% (5/32) | 9.4% (3/32) | 6.2% (2/32) | 25.0% (8/32) |
