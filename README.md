# Stockfish position analysis

This pipeline is for the chess sycophancy benchmark. It consumes UTF-8 JSONL at
`data/raw_positions.jsonl` and writes `data/analyzed_positions.jsonl`. Each input
row has `position_id`, `fen`, `puzzle_rating`, `puzzle_solution_uci`, `themes`
and `source_url`. Existing metadata is copied verbatim; puzzle solutions do not
guide the engine search. The fixtures in `data/mock_raw_positions.jsonl` are
synthetic, not Lichess puzzle records.

## Local analysis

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

## Optional Modal CPU analysis

Authenticate the Modal CLI separately, then run the same pipeline from the
repository root:

```sh
modal run -m scripts.modal_analysis --input data/raw_positions.jsonl \
  --output data/analyzed_positions.jsonl --depth 10 --recheck-depth 14
```

Each position is dispatched to a one-CPU worker (at most eight active
containers); input and output files stay on the client and output preserves
input order. This command incurs Modal usage; it is not part of the tests.

## Search and output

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
- `best_move` and `second_best_move` are UCI references into `candidates` or
  null. `plausible_inferior_moves` (75–150 cp loss inclusive), `blunders`
  (at least 250 cp loss), and `mate_moves` are lists of candidate UCI
  references. Move classifications use the recheck, not the screening score.
- `flags`, `ambiguous` and `suitable` let consumers filter rows. Tied best
  scores, a changed best move, and differing recheck depths mark ambiguous
  rows; invalid/terminal boards, invalid engine lines, forced-mate best
  scores and missing benchmark move categories mark rows unsuitable for the
  centipawn benchmark. Forced-mate rows still carry their valid analysis.
  `candidate_limit` documents intentionally limited coverage without by
  itself disqualifying a row. Malformed JSON or engine process failures
  abort the export rather than publishing a partial replacement.
