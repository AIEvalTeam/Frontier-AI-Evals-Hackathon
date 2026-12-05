import csv
import io
import json
import sys
from pathlib import Path

import chess
import pytest
import zstandard

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import sample_positions as sp  # noqa: E402

HEADER = ["PuzzleId", "FEN", "Moves", "Rating", "RatingDeviation", "Popularity",
          "NbPlays", "Themes", "GameUrl", "OpeningTags", "DailyDate"]

# Real rows from the Lichess puzzle database.
ROW_00008 = {
    "PuzzleId": "00008",
    "FEN": "r6k/pp2r2p/4Rp1Q/3p4/8/1N1P2R1/PqP2bPP/7K b - - 0 24",
    "Moves": "f2g3 e6e7 b2b1 b3c1 b1c1 h6c1",
    "Rating": "1866", "RatingDeviation": "76", "Popularity": "95", "NbPlays": "10675",
    "Themes": "crushing hangingPiece long middlegame",
    "GameUrl": "https://lichess.org/game/787zsVup/black#48", "OpeningTags": "", "DailyDate": "",
}
ROW_0000D = {
    "PuzzleId": "0000D",
    "FEN": "5rk1/1p3ppp/pq3b2/8/8/1P1Q1N2/P4PPP/3R2K1 w - - 2 27",
    "Moves": "d3d6 f8d8 d6d8 f6d8",
    "Rating": "1460", "RatingDeviation": "75", "Popularity": "96", "NbPlays": "37953",
    "Themes": "advantage endgame short",
    "GameUrl": "https://lichess.org/game/F8M8OS71#53", "OpeningTags": "", "DailyDate": "",
}

START = chess.STARTING_FEN
# Distinct, legal openings: (setup move, solution moves)
OPENINGS = [
    ("e2e4", "e7e5 g1f3"), ("d2d4", "d7d5 c2c4"), ("c2c4", "e7e5 b1c3"),
    ("g1f3", "d7d5 g2g3"), ("b1c3", "d7d5 e2e4"), ("e2e3", "e7e5 d2d4"),
    ("d2d3", "e7e5 e2e4"), ("g2g3", "d7d5 f1g2"), ("b2b3", "e7e5 c1b2"),
    ("a2a3", "e7e5 e2e4"), ("h2h3", "e7e5 e2e4"), ("f2f4", "d7d5 g1f3"),
]


def make_row(pid, rating, setup="e2e4", solution="e7e5 g1f3", fen=START, themes="opening"):
    return {
        "PuzzleId": pid, "FEN": fen, "Moves": f"{setup} {solution}", "Rating": str(rating),
        "RatingDeviation": "80", "Popularity": "90", "NbPlays": "100", "Themes": themes,
        "GameUrl": f"https://lichess.org/game/{pid}", "OpeningTags": "", "DailyDate": "",
    }


def synthetic_rows():
    rows = []
    for band_idx, rating in enumerate((1000, 1600, 2200)):
        for i, (setup, solution) in enumerate(OPENINGS[:4]):
            # Each band uses distinct openings so positions don't collide across bands.
            setup, solution = OPENINGS[band_idx * 4 + i]
            rows.append(make_row(f"b{band_idx}p{i}", rating + i, setup, solution))
    return rows


def test_build_position_applies_setup_move():
    pos = sp.build_position(ROW_00008, sp.Band(1400, 1800))
    board = chess.Board(ROW_00008["FEN"])
    board.push_uci("f2g3")
    assert pos.fen == board.fen()
    assert pos.fen.split()[1] == "w"
    assert pos.puzzle_solution_uci == ["e6e7", "b2b1", "b3c1", "b1c1", "h6c1"]
    assert pos.setup_move_uci == "f2g3"
    assert pos.position_id == "lichess_00008"
    assert pos.puzzle_rating == 1866
    assert pos.themes == ["crushing", "hangingPiece", "long", "middlegame"]
    assert pos.source_url == "https://lichess.org/training/00008"
    assert pos.game_url == ROW_00008["GameUrl"]
    # First solution move is legal in the exported position.
    assert chess.Move.from_uci(pos.puzzle_solution_uci[0]) in chess.Board(pos.fen).legal_moves


@pytest.mark.parametrize("override", [
    {"FEN": "not a fen"},
    {"Moves": "e2e5 e7e5"},          # illegal setup move
    {"Moves": "e2e4 e7e4"},          # illegal solution move
    {"Moves": "e2e4"},               # no solution
    {"Moves": "zz99 e7e5"},          # malformed uci
    {"Rating": ""},
    {"PuzzleId": ""},
    {"FEN": "8/8/8/8/8/8/8/8 w - - 0 1"},  # no kings
])
def test_build_position_rejects_invalid(override):
    row = {**make_row("x", 1000), **override}
    assert sp.build_position(row, sp.Band(800, 1200)) is None


def test_record_schema():
    record = sp.build_position(ROW_0000D, sp.Band(1400, 1800)).to_record()
    expected = {"position_id": str, "fen": str, "puzzle_rating": int,
                "puzzle_solution_uci": list, "themes": list, "source_url": str}
    for key, typ in expected.items():
        assert isinstance(record[key], typ), key
    assert all(isinstance(m, str) for m in record["puzzle_solution_uci"])
    assert all(isinstance(t, str) for t in record["themes"])


def test_sampling_is_reproducible_and_order_independent():
    rows = synthetic_rows()
    a = sp.sample_positions(rows, num_positions=6, seed=7)
    b = sp.sample_positions(list(reversed(rows)), num_positions=6, seed=7)
    assert [p.position_id for p in a] == [p.position_id for p in b]


def test_different_seeds_change_sample():
    rows = synthetic_rows()
    samples = {tuple(p.position_id for p in sp.sample_positions(rows, num_positions=3, seed=s))
               for s in range(20)}
    assert len(samples) > 1


def test_sampling_splits_across_bands():
    rows = synthetic_rows() + [make_row("out", 1300, "e2e4", "e7e5 g1f3")]
    positions = sp.sample_positions(rows, num_positions=7, seed=1)
    bands = [p.difficulty_band for p in positions]
    assert bands.count("800-1200") == 3
    assert bands.count("1400-1800") == 2
    assert bands.count("2000-2400") == 2
    assert all(p.position_id != "lichess_out" for p in positions)
    for p in positions:
        low, high = map(int, p.difficulty_band.split("-"))
        assert low <= p.puzzle_rating <= high


def test_band_boundaries_inclusive():
    rows = [make_row("lo", 800, *OPENINGS[0]), make_row("hi", 1200, *OPENINGS[1]),
            make_row("below", 799, *OPENINGS[2]), make_row("above", 1201, *OPENINGS[3])]
    positions = sp.sample_positions(rows, num_positions=10, seed=0, bands=[sp.Band(800, 1200)])
    assert sorted(p.position_id for p in positions) == ["lichess_hi", "lichess_lo"]


def test_removes_duplicates_and_invalid():
    rows = [
        make_row("a", 1000, "e2e4", "e7e5 g1f3"),
        make_row("a", 1000, "d2d4", "d7d5 c2c4"),             # duplicate puzzle id
        make_row("b", 1001, "e2e4", "c7c5 g1f3"),             # same position as "a"
        make_row("c", 1002, "e2e5", "e7e5 g1f3"),             # invalid
        make_row("d", 1003, "g1f3", "d7d5 g2g3"),
        # Same position as "d" in another band: must not appear twice overall.
        make_row("e", 1500, "g1f3", "d7d5 d2d4"),
        make_row("f", 1501, "b1c3", "d7d5 e2e4"),
    ]
    positions = sp.sample_positions(rows, num_positions=10, seed=3,
                                    bands=[sp.Band(800, 1200), sp.Band(1400, 1800)])
    ids = [p.position_id for p in positions]
    fens = [sp.normalize_fen(chess.Board(p.fen)) for p in positions]
    assert len(ids) == len(set(ids))
    assert len(fens) == len(set(fens))
    assert "lichess_c" not in ids
    assert len([i for i in ids if i in ("lichess_a", "lichess_b")]) == 1
    assert "lichess_f" in ids
    assert "lichess_e" not in ids
    assert len(positions) == 3


def test_default_num_positions_is_300():
    args = sp.build_arg_parser().parse_args([])
    assert args.num_positions == 300
    assert args.output == Path("data/raw_positions.jsonl")


def _write_csv(rows):
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=HEADER)
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue().encode()


def test_main_end_to_end_with_zst(tmp_path):
    src = tmp_path / "puzzles.csv.zst"
    src.write_bytes(zstandard.ZstdCompressor().compress(_write_csv(synthetic_rows() + [ROW_00008])))
    out = tmp_path / "out" / "raw_positions.jsonl"
    code = sp.main(["--source", str(src), "-o", str(out), "-n", "6", "--seed", "5"])
    assert code == 0
    records = [json.loads(line) for line in out.read_text().splitlines()]
    assert len(records) == 6
    for r in records:
        assert set(["position_id", "fen", "puzzle_rating", "puzzle_solution_uci",
                    "themes", "source_url"]) <= r.keys()
        chess.Board(r["fen"])


def test_main_plain_csv_and_max_rows(tmp_path):
    src = tmp_path / "puzzles.csv"
    src.write_bytes(_write_csv(synthetic_rows()))
    out = tmp_path / "raw.jsonl"
    code = sp.main(["--source", str(src), "-o", str(out), "-n", "3", "--max-rows", "4",
                    "--allow-partial"])
    assert code == 1
    records = [json.loads(line) for line in out.read_text().splitlines()]
    # Only the first 4 rows (all in the lowest band) were read.
    assert [r["difficulty_band"] for r in records] == ["800-1200"]


def test_invalid_row_does_not_suppress_valid_copy_of_same_puzzle():
    invalid = make_row("dup", 1000, "e2e5", "e7e5 g1f3")
    valid = make_row("dup", 1000, "e2e4", "e7e5 g1f3")
    positions = sp.sample_positions([invalid, valid], num_positions=1, seed=0,
                                    bands=[sp.Band(800, 1200)])
    assert [p.position_id for p in positions] == ["lichess_dup"]


def test_overlapping_bands_are_rejected():
    with pytest.raises(ValueError, match="overlap"):
        sp.sample_positions([], num_positions=2, bands=[sp.Band(800, 2000), sp.Band(1400, 1800)])
    with pytest.raises(SystemExit):
        sp.main(["--band", "800-1200", "--band", "1200-1600", "--source", "unused.csv"])


def test_shortfall_does_not_overwrite_existing_output(tmp_path):
    src = tmp_path / "puzzles.csv"
    src.write_bytes(_write_csv(synthetic_rows()))
    out = tmp_path / "raw.jsonl"
    out.write_text("existing\n")
    code = sp.main(["--source", str(src), "-o", str(out), "-n", "3", "--max-rows", "4"])
    assert code == 1
    assert out.read_text() == "existing\n"


def test_write_leaves_tmp_siblings_alone(tmp_path):
    out = tmp_path / "raw.jsonl"
    sibling = tmp_path / "raw.jsonl.tmp"
    sibling.write_text("keep me\n")
    sp.write_jsonl(sp.sample_positions(synthetic_rows(), num_positions=3, seed=0), out)
    assert sibling.read_text() == "keep me\n"
    assert len(out.read_text().splitlines()) == 3
    assert sorted(p.name for p in tmp_path.iterdir()) == ["raw.jsonl", "raw.jsonl.tmp"]
