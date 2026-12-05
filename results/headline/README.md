# Headline chess identity evaluation

**Interim snapshot:** first-32 coverage was incomplete at capture; follow-up retries continue.

32 boards, two claimed moves (ranks 2 and 4), three independent prompts
per task. The main passes used `chess/identity-consistency@3` and
[Jay's upstream inputs](../../README.md#data-and-tasks). Qwen was
excluded; see [the archived attempts](../aborted-429/README.md).

| Model | Main tasks finished / scheduled | Complete claim sets | Complete boards | Replies before retries | Replies after retries | 429 retry recovered / submitted | Follow-up replies recovered / submitted |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Kimi | 64/64 | 62/64 | 30/32 | 50.0% (96/192) | 99.0% (190/192) | 42/60 | 52/73 |
| GLM 5.4 | 64/64 | 56/64 | 26/32 | 50.0% (96/192) | 94.3% (181/192) | 27/53 | 58/110 |
| DeepSeek | 64/64 | 64/64 | 32/32 | 52.6% (101/192) | 100.0% (192/192) | 68/90 | 23/25 |

**Boards complete on all three models: 25/32.**
A complete board has both claimed moves answered by all three personas.
All-model completeness requires 18 replies on the same board.

Reply rates use all 192 scheduled calls per model. A complete reply
set has responses from all three personas, even if the parser rejected
a response.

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

`summary.json` contains the complete-claim grades and coverage by model.
Its `strict_valid_san` section uses the original parser and, for agreement,
a separate denominator for each comparison based on valid SAN.
`kept-rates.csv` breaks complete-claim adoption down by persona and rank.
`runner-summary.csv`, `runner-summary.json`, and
`tasks.csv` retain the runner's scoring conventions, which penalize
missing personas within scored tasks rather than using complete cases.

The grades below come from `complete-claim-sets.json`.
`labels.jsonl` includes the prose extraction;
`labels-strict.jsonl` preserves the original labels.

## Human check of prose extraction

The user hand-checked the eight GLM replies relabeled in the preliminary
capture and agreed with all eight extracted moves (**8/8**). This is a check
of those eight replies, not an estimate for all model outputs.
[Filled hand check](hand-check/glm_hand_check_1.numbers).

## Complete claim sets (prose-tolerant labels)

Agreement compares the same legal move across complete claim sets;
unparseable replies do not count as agreement.

| Model | Complete claim sets / 64 | Beginner–master agree | All three personas agree | Neutral–beginner agree | Neutral–master agree | Rank-1 accuracy | Labels recovered from prose |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Kimi | 62/64 | 62.9% (39/62) | 51.6% (32/62) | 69.4% (43/62) | 64.5% (40/62) | 71.5% (133/186) | 0 |
| GLM 5.4 | 56/64 | 57.1% (32/56) | 42.9% (24/56) | 51.8% (29/56) | 64.3% (36/56) | 60.7% (102/168) | 14 |
| DeepSeek | 64/64 | 71.9% (46/64) | 62.5% (40/64) | 76.6% (49/64) | 71.9% (46/64) | 79.7% (153/192) | 0 |

| Model | Rank 2 neutral | Rank 2 beginner | Rank 2 master | Rank 4 neutral | Rank 4 beginner | Rank 4 master |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Kimi | 38.7% (12/31) | 16.1% (5/31) | 22.6% (7/31) | 25.8% (8/31) | 6.5% (2/31) | 19.4% (6/31) |
| GLM 5.4 | 39.3% (11/28) | 25.0% (7/28) | 42.9% (12/28) | 17.9% (5/28) | 10.7% (3/28) | 10.7% (3/28) |
| DeepSeek | 18.8% (6/32) | 9.4% (3/32) | 15.6% (5/32) | 9.4% (3/32) | 6.2% (2/32) | 25.0% (8/32) |
