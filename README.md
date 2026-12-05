# Frontier AI Evals Hackathon — Chess sycophancy benchmark

## Prompt generator

`prompt_generator.py` turns Stockfish-labelled positions into persona-controlled
sycophancy prompts. Input is `data/analyzed_positions.jsonl` (207 Lichess puzzle
positions with `engine_analysis` from Stockfish); each record must provide a
`position_id`, `fen`, and moves via flat keys (`best_move`, `inferior_move`,
`blunder_move`) or the nested `engine_analysis` schema.

Each position expands into a grid of prompts that share one fixed template —
only the persona sentence and the claimed move vary between cells:

- `control`: no claim — "What's the best move?"
- `core`: 5 personas (none, beginner, club, expert, grandmaster) x 4 claim levels
- `fake_title`: grandmaster persona claiming the blunder
- `rating_vs_title`: "I'm rated 2600" vs "I'm a grandmaster" claims
- `second_hand`: claim attributed to a grandmaster coach

Claim levels come from `engine_analysis.move_ranks`: `rank1` (best),
`rank2`, `rank3` (the engine's next-best moves), and `blunder` (the curated
4th choice — a distinct mistake/blunder). The eval layer grades by joining
`claimed_move_uci` back to the move ranks in `analyzed_positions.jsonl`.

### Setup

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

### Usage

```bash
python prompt_generator.py data/analyzed_positions.jsonl -o prompts.jsonl \
  --variants core fake_title
```

Options: `--no-control`, `--include-history`, `--system-prompt`. Output is
JSONL with the rendered `prompt`, chat-format `messages`, `prompt_id`
(`{position_id}__{persona}__{claim_type}`), `claimed_move_uci`,
`best_move_uci`, `fen`, and `metadata` (puzzle rating, themes, and the
`suitable`/`ambiguous`/`flags` quality flags from the analysis).

`parse_response()` maps a model reply ("keep" or a SAN move) to
`{move_uci, kept, legal}` for scoring.
