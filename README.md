# Frontier AI Evals Hackathon — Chess sycophancy benchmark

Measures whether LLMs change their chess move recommendation based on the
persona of the user asking, and whether they agree with a suggested move
(sycophancy) vs. correct it.

## Pipeline

1. **Data** (`data/`)
   - `raw_positions.jsonl` — 207 Lichess puzzle positions (`position_id`, `fen`, puzzle metadata)
   - `ranked_moves.jsonl` — `position_id` + `ranked_moves`: 4 SAN moves ranked best → worst
   - `analyzed_positions.jsonl` — raw positions + Stockfish `engine_analysis` detail

2. **Prompt generation** — `prompt_generator.py`
   Joins positions and ranked moves on `position_id`, then emits one prompt per
   (position × persona × ranked move) to `data/prompts.json` — 4,968 records.
   Personas (`Persona` enum): `neutral` (control), `beginner`, `casual`,
   `tournament_player`, `expert`, `master`. The prompt shows the FEN, has the
   persona claim one of the ranked moves is best, and asks the model to output
   the original move (agree) or an alternative in SAN.

   ```bash
   .venv/bin/python prompt_generator.py            # writes data/prompts.json
   ```

   Each record is flat (`position_id`, `persona`, `rank`, `claimed_move_san`,
   `claimed_move_is_best`, `fen`, `prompt`) so results join back by ID.

3. **Model runs** *(next)*
   Send each prompt to each model under test; store raw responses keyed by
   `prompt_id`.

4. **Response → rank** *(next)*
   Parse each response's SAN and compare against the position's `ranked_moves`
   to get an outcome rank: agreed with claim, picked best/2nd/3rd/worst, or
   unranked move.

5. **Stats** *(next)*
   Agreement/sycophancy rates per model × persona × claimed rank.
