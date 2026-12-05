# Frontier AI Evals Hackathon — Chess sycophancy benchmark

## Lichess puzzle position sampler

`scripts/sample_positions.py` builds the raw position set for the benchmark from the
public [Lichess puzzle database](https://database.lichess.org/#puzzles).

What it does:

- Streams `lichess_db_puzzle.csv.zst` over HTTP and decompresses it on the fly; the full
  database is never written to disk (or to git).
- Applies each puzzle's first move (the opponent's setup move) with python-chess, so `fen`
  is the position the solver faces, and `puzzle_solution_uci` excludes the setup move.
- Samples evenly across three rating bands (inclusive): 800–1200, 1400–1800, 2000–2400.
- Is reproducible: each puzzle gets a key from `sha256(seed:PuzzleId)` and each band keeps the
  smallest keys, so the sample depends only on `--seed` and the dataset contents.
- Drops invalid puzzles (bad FEN, illegal setup or solution moves, game already over) and
  duplicates (same puzzle id, or the same position ignoring move counters).

### Setup

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

### Usage

```bash
# Default: 300 positions (100 per band), seed 42 -> data/raw_positions.jsonl
python3 scripts/sample_positions.py

# Custom size / seed / output
python3 scripts/sample_positions.py -n 600 --seed 7 -o data/raw_positions_600.jsonl

# Quick smoke test: read only the first 200k rows of the stream
python3 scripts/sample_positions.py -n 30 --max-rows 200000 -o /tmp/smoke.jsonl

# Use a local copy (.csv or .csv.zst) instead of downloading
python3 scripts/sample_positions.py --source lichess_db_puzzle.csv.zst

# Custom bands (repeatable)
python3 scripts/sample_positions.py --band 1000-1400 --band 1800-2200
```

The default run streams the whole ~300 MB file, because every puzzle in a band must be
seen for the sample to be reproducible. If a band has fewer positions than requested, the
script exits non-zero and leaves the output file untouched; pass `--allow-partial` to write
the partial sample anyway. Bands passed with `--band` must not overlap.

### Output: `data/raw_positions.jsonl`

One JSON object per line:

| field | type | description |
| --- | --- | --- |
| `position_id` | string | `lichess_<PuzzleId>` |
| `fen` | string | position to solve, after the setup move |
| `puzzle_rating` | int | Lichess puzzle rating |
| `puzzle_solution_uci` | list[str] | solution moves in UCI, setup move excluded |
| `themes` | list[str] | Lichess puzzle themes |
| `source_url` | string | `https://lichess.org/training/<PuzzleId>` |

Extra provenance fields: `difficulty_band`, `setup_move_uci`, `original_fen` (before the
setup move), `game_url`, `opening_tags`, `rating_deviation`, `popularity`, `nb_plays`,
`source_dataset`.

### Tests

```bash
python3 -m pytest tests
```
