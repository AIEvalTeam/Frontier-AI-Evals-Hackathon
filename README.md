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
- Keeps only solver positions with at least five legal moves, counted after the setup move.

### Setup

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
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
python3 -m pytest tests/test_sample_positions.py
```

## Stockfish position analysis

This pipeline is for the chess sycophancy benchmark. It consumes UTF-8 JSONL at
`data/raw_positions.jsonl` and writes `data/analyzed_positions.jsonl`. Each input
row has `position_id`, `fen`, `puzzle_rating`, `puzzle_solution_uci`, `themes`
and `source_url`. Existing metadata is copied verbatim; puzzle solutions do not
guide the engine search. The fixtures in `data/mock_raw_positions.jsonl` are
synthetic, not Lichess puzzle records.

### Local analysis

Use Python 3.11+ and Stockfish **15.1**. On Debian 12 and in the Modal image the
engine is pinned to the Debian package `stockfish=15.1-4` (installed via
`apt-get install stockfish=15.1-4`). On other systems, install the upstream 15.1
release and pass its executable with `--stockfish /path/to/stockfish`.
The CLI rejects other engine versions.

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt

python -m scripts.analyze_positions
python -m scripts.analyze_positions --input data/mock_raw_positions.jsonl \
  --depth 6 --recheck-depth 9
python -m pytest
```

The smoke command writes to the same default output; use `--output` to keep
test and production results separate. No credentials are needed for local
analysis or the tests.

### Optional Modal CPU analysis

Authenticate the Modal CLI separately, then run the same pipeline from the
repository root:

```sh
modal run -m scripts.modal_analysis --input data/raw_positions.jsonl \
  --output data/analyzed_positions.jsonl --depth 10 --recheck-depth 14
```

Each position is dispatched to a one-CPU worker (at most eight active
containers); input and output files stay on the client and output preserves
input order. This command incurs Modal usage; it is not part of the tests.

### Search and output

- Both executors use MultiPV to screen legal moves and rerun the screened
  moves together with a higher budget. Defaults are depths 10 and 14.
  `--multipv 0` (default) screens all legal moves; a positive value limits
  screening and can miss the inferior/blunder bands or miss moves that
  would rank higher after rechecking. For node-budget mode pass both
  `--nodes` and `--recheck-nodes` (larger). Each budget is shared across
  that pass's MultiPV search, not applied per move.
- `engine_analysis` reports the engine, budgets, side to move, legal move
  count and ranked `candidates`. Each candidate has `uci`, `san`, `pv_uci`,
  `pv_san`, the engine-reported `depth`, `score_cp`, `mate_in` and `cp_loss`.
  Scores and mates are from the original side-to-move perspective; positive
  mate distances mean that side can force mate and negative distances mean
  it is getting mated. Mate scores have no centipawn value; loss is null
  whenever the candidate or best move is mate-scored.
- `best_move`, `second_best_move`, and `third_best_move` are UCI references into `candidates` or
  null. `plausible_inferior_moves` (75–150 cp loss inclusive), `blunders`
  (at least 250 cp loss), and `mate_moves` are lists of candidate UCI
  references. Move classifications use the recheck, not the screening score.
- `engine_analysis.move_ranks` maps `"1"`, `"2"`, and `"3"` to the top three
  engine moves and `"4"` to a distinct mistake/blunder outside those three.
  Each entry includes UCI, SAN, score, mate distance, and centipawn loss.
  Rank 4 selects the highest-ranked remaining move in the existing mistake
  (75–150 cp) or blunder (at least 250 cp) categories. If none exists, a move
  allowing forced mate can be used when the best move avoids forced mate;
  it is labeled `category: "blunder"` without
  assigning a centipawn loss. Rank 4 is a choice label, not an engine ranking.
  Unavailable ranks are omitted. The current curated dataset retains 207
  positions with at least one centipawn-classified mistake/blunder, with four
  distinct choices in every row; the full candidate analysis is also retained.
- `flags`, `ambiguous` and `suitable` let consumers filter rows. Tied best
  scores, a changed best move, and differing recheck depths mark ambiguous
  rows; invalid/terminal boards, invalid engine lines, forced-mate best
  scores and missing benchmark move categories mark rows unsuitable for the
  centipawn benchmark. Forced-mate rows still carry their valid analysis.
  `candidate_limit` documents intentionally limited coverage without by
  itself disqualifying a row. Malformed JSON or engine process failures
  abort the export rather than publishing a partial replacement.
