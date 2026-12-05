from contextlib import nullcontext
from unittest.mock import Mock

import chess
import chess.engine
import pytest

from scripts.analyze_positions import SearchSettings, analyze_position, read_positions, write_results

BLACK_FEN = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1"


def line(*uci, score, pov=chess.WHITE, depth=14):
    return {
        "pv": [chess.Move.from_uci(move) for move in uci],
        "score": chess.engine.PovScore(score, pov),
        "depth": depth,
    }


def engine_with(*passes):
    streams = [
        nullcontext(iter({**info, "multipv": slot} for slot, info in enumerate(infos, 1)))
        for infos in passes
    ]
    return Mock(id={"name": "Stockfish 15.1"}, analysis=Mock(side_effect=streams))


def test_final_search_changes_ranking_and_normalizes_to_black():
    record = {"position_id": "black", "fen": BLACK_FEN, "themes": ["opening"], "puzzle_rating": 900}
    cp = chess.engine.Cp
    screen = [
        line("c7c5", score=cp(-40), depth=10), line("e7e5", score=cp(-30), depth=10),
        line("e7e6", score=cp(0), depth=10), line("c7c6", score=cp(15), depth=10),
        line("b7b6", score=cp(100), depth=10), line("g7g5", score=cp(200), depth=10),
    ]
    final = [
        line("e7e5", "g1f3", score=cp(-30)),
        line("c7c5", score=cp(45)),
        line("e7e6", score=cp(120)),
        line("c7c6", score=cp(121)),
        line("b7b6", score=cp(219)),
        line("g7g5", score=cp(220)),
    ]
    engine = engine_with(screen, final)
    output = analyze_position(record, engine, SearchSettings(multipv=6))
    assert {key: output[key] for key in record} == record
    analysis = output["engine_analysis"]
    assert analysis["side_to_move"] == "black"
    assert analysis["best_move"] == "e7e5"
    assert analysis["second_best_move"] == "c7c5"
    assert analysis["third_best_move"] == "e7e6"
    assert [analysis["move_ranks"][str(rank)]["uci"] for rank in range(1, 5)] == [
        "e7e5", "c7c5", "e7e6", "g7g5",
    ]
    assert analysis["move_ranks"]["4"]["category"] == "blunder"
    assert analysis["plausible_inferior_moves"] == ["c7c5", "e7e6"]
    assert analysis["blunders"] == ["g7g5"]
    assert [c["cp_loss"] for c in analysis["candidates"]] == [0, 75, 150, 151, 249, 250]
    assert analysis["candidates"][0] == {
        "uci": "e7e5", "san": "e5", "pv_uci": ["e7e5", "g1f3"], "pv_san": ["e5", "Nf3"],
        "depth": 14, "score_cp": 30, "mate_in": None, "cp_loss": 0,
    }
    assert analysis["flags"] == ["candidate_limit", "best_move_changed_on_recheck"]
    assert analysis["ambiguous"] and not analysis["suitable"]
    first, second = engine.analysis.call_args_list
    assert first.args[1].depth == 10 and first.kwargs["multipv"] == 6
    assert second.args[1].depth == 14
    assert second.kwargs["root_moves"] == [info["pv"][0] for info in screen]


def test_rank_four_uses_distinct_forced_mate_when_scored_blunder_is_in_top_three():
    lines = [
        line("e7e5", score=chess.engine.Cp(500), pov=chess.BLACK),
        line("c7c5", score=chess.engine.Cp(0), pov=chess.BLACK),
        line("e7e6", score=chess.engine.Mate(-6), pov=chess.BLACK),
        line("c7c6", score=chess.engine.Mate(-2), pov=chess.BLACK),
        line("g7g5", score=chess.engine.Mate(-1), pov=chess.BLACK),
    ]
    analysis = analyze_position(
        {"fen": BLACK_FEN}, engine_with(lines, lines), SearchSettings(multipv=5)
    )["engine_analysis"]
    ranks = analysis["move_ranks"]
    assert len({entry["uci"] for entry in ranks.values()}) == 4
    assert ranks["4"]["uci"] == "c7c6"
    assert ranks["4"]["category"] == "blunder"
    assert ranks["4"]["mate_in"] == -2
    assert ranks["4"]["cp_loss"] is None
    assert analysis["blunders"] == ["c7c5"]


@pytest.mark.parametrize("forced", [True, False])
def test_mates_are_ranked_but_never_bucketed_as_centipawns(forced):
    mate, cp = chess.engine.Mate, chess.engine.Cp
    best = mate(3) if forced else cp(30)
    lines = [
        line("g7g5", score=mate(2)),
        line("c7c5", score=cp(45)),
        line("e7e5", score=best, pov=chess.BLACK),
    ]
    analysis = analyze_position(
        {"fen": BLACK_FEN}, engine_with(lines, lines), SearchSettings(multipv=3)
    )["engine_analysis"]
    assert analysis["best_move"] == "e7e5"
    assert analysis["candidates"][-1]["mate_in"] == -2
    assert analysis["candidates"][-1]["score_cp"] is None
    assert analysis["candidates"][-1]["cp_loss"] is None
    assert ("forced_mate" in analysis["flags"]) == forced
    if forced:
        assert analysis["mate_moves"] == ["e7e5", "g7g5"]
        assert analysis["candidates"][0]["mate_in"] == 3
        assert all(candidate["cp_loss"] is None for candidate in analysis["candidates"])
    else:
        assert not analysis["blunders"]
        assert analysis["plausible_inferior_moves"] == ["c7c5"]


@pytest.mark.parametrize(("fen", "flag"), [
    ("bad fen", "invalid_fen"),
    ("8/8/8/8/8/8/8/8 w - - 0 1", "invalid_board"),
    ("4k3/8/8/8/8/8/8/4K3 w - - 0 1", "terminal_position"),
])
def test_invalid_or_terminal_boards_never_reach_engine(fen, flag):
    engine = engine_with()
    analysis = analyze_position({"fen": fen}, engine, SearchSettings())["engine_analysis"]
    assert analysis["flags"] == [flag]
    assert not analysis["suitable"]
    engine.analysis.assert_not_called()


@pytest.mark.parametrize(("pv", "flag"), [
    (("e7e4",), "invalid_engine_line"),
    (("e7e5", "e4e5"), "illegal_engine_pv"),
])
def test_invalid_engine_moves_cannot_be_exported(pv, flag):
    bad = [line(*pv, score=chess.engine.Cp(40))]
    analysis = analyze_position(
        {"fen": BLACK_FEN}, engine_with(bad), SearchSettings(multipv=1)
    )["engine_analysis"]
    assert flag in analysis["flags"]
    assert not analysis["candidates"]
    assert analysis["best_move"] is None


def test_tied_best_and_mixed_depths_are_ambiguous():
    lines = [line("e7e5", score=chess.engine.Cp(0)), line("c7c5", score=chess.engine.Cp(0), depth=13)]
    analysis = analyze_position(
        {"fen": BLACK_FEN}, engine_with(lines, lines), SearchSettings(multipv=2)
    )["engine_analysis"]
    assert "tied_best_moves" in analysis["flags"]
    assert "mixed_recheck_depths" in analysis["flags"]
    assert analysis["ambiguous"] and not analysis["suitable"]


@pytest.mark.parametrize("bound", ["lowerbound", "upperbound"])
def test_node_cutoff_uses_last_complete_exact_iteration(bound):
    cp = chess.engine.Cp
    complete = [
        dict(line("e7e5", score=cp(-10), depth=4), multipv=1),
        dict(line("c7c5", score=cp(80), depth=4), multipv=2),
        dict(line("e7e6", score=cp(250), depth=4), multipv=3),
    ]
    interrupted = [
        dict(line("c7c5", score=cp(-100), depth=5), multipv=1),
        dict(line("e7e5", score=cp(-100), depth=5), **{"multipv": 2, bound: True}),
        complete[2],
    ]
    engine = engine_with(complete)
    engine.analysis.side_effect = [
        nullcontext(iter(complete)), nullcontext(iter(complete + interrupted)),
    ]
    settings = SearchSettings(nodes=500, recheck_nodes=1000, multipv=3)
    analysis = analyze_position({"fen": BLACK_FEN}, engine, settings)["engine_analysis"]

    assert analysis["best_move"] == "e7e5"
    assert analysis["second_best_move"] == "c7c5"
    assert [c["depth"] for c in analysis["candidates"]] == [4, 4, 4]
    assert [c["cp_loss"] for c in analysis["candidates"]] == [0, 90, 260]
    assert analysis["suitable"]


def test_node_cutoff_without_complete_iteration_keeps_exact_subset():
    cp = chess.engine.Cp
    exact = line("e7e5", score=cp(-10), depth=1)
    bounded = dict(line("c7c5", score=cp(80), depth=1), upperbound=True)
    engine = engine_with([exact, bounded], [exact])
    settings = SearchSettings(nodes=20, recheck_nodes=50, multipv=5)
    analysis = analyze_position({"fen": BLACK_FEN}, engine, settings)["engine_analysis"]

    assert [c["uci"] for c in analysis["candidates"]] == ["e7e5"]
    assert "incomplete_engine_lines" in analysis["flags"]
    assert analysis["third_best_move"] is None
    assert not analysis["suitable"]
    assert engine.analysis.call_args.kwargs["root_moves"] == [chess.Move.from_uci("e7e5")]


def test_unbounded_cutoff_snapshot_cannot_reclassify_last_completed_best_move():
    cp = chess.engine.Cp
    complete = [
        dict(line("e7e5", score=cp(-10), depth=4), multipv=1, nodes=420, seldepth=5),
        dict(line("c7c5", score=cp(80), depth=4), multipv=2, nodes=420, seldepth=4),
        dict(line("e7e6", score=cp(250), depth=4), multipv=3, nodes=420, seldepth=6),
    ]
    cutoff = [
        dict(line("c7c5", score=cp(-280), depth=5), multipv=1, nodes=1000, seldepth=5),
        dict(line("e7e5", score=cp(-10), depth=5), multipv=2, nodes=1000, seldepth=5),
        dict(line("e7e6", score=cp(250), depth=5), multipv=3, nodes=1000, seldepth=5),
    ]
    engine = engine_with(complete)
    progress = [dict(info, nodes=900) for info in cutoff]
    engine.analysis.side_effect = [
        nullcontext(iter(complete)), nullcontext(iter(complete + progress + cutoff)),
    ]
    settings = SearchSettings(nodes=500, recheck_nodes=1000, multipv=3)
    analysis = analyze_position({"fen": BLACK_FEN}, engine, settings)["engine_analysis"]

    assert analysis["best_move"] == "e7e5"
    assert analysis["blunders"] == ["e7e6"]
    assert [c["depth"] for c in analysis["candidates"]] == [4, 4, 4]


def test_node_budget_and_configuration_validation():
    settings = SearchSettings(nodes=1_000, recheck_nodes=2_000)
    assert settings.limit() == chess.engine.Limit(nodes=1_000)
    assert settings.limit(recheck=True) == chess.engine.Limit(nodes=2_000)
    with pytest.raises(ValueError, match="Node mode requires both"):
        SearchSettings(nodes=1_000)
    with pytest.raises(ValueError, match="Recheck depth must exceed"):
        SearchSettings(depth=12, recheck_depth=10)


def test_jsonl_round_trip_and_failed_export_does_not_replace_output(tmp_path):
    source = tmp_path / "source.jsonl"
    target = tmp_path / "data" / "out.jsonl"
    source.write_text('{"position_id":"test"}\n\n', encoding="utf-8")
    assert write_results(source, target, read_positions(source)) == 1
    assert list(read_positions(target)) == [{"position_id": "test"}]
    source.write_text('{"position_id":"another"}\nnot json\n', encoding="utf-8")
    with pytest.raises(ValueError, match=":2: invalid JSON"):
        write_results(source, target, read_positions(source))
    assert list(read_positions(target)) == [{"position_id": "test"}]
    with pytest.raises(ValueError, match="paths must differ"):
        write_results(source, source, read_positions(source))


@pytest.mark.parametrize("token", ["NaN", "Infinity", "-Infinity"])
def test_input_rejects_nonfinite_json_constants(tmp_path, token):
    source = tmp_path / "source.jsonl"
    source.write_text(f'\n{{"metadata": [{token}]}}\n', encoding="utf-8")

    with pytest.raises(ValueError, match=rf"source\.jsonl:2: invalid JSON: non-finite JSON number: {token}"):
        list(read_positions(source))


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_output_rejects_nonfinite_numbers(tmp_path, value):
    target = tmp_path / "out.jsonl"
    target.write_text('{"position_id":"existing"}\n', encoding="utf-8")

    with pytest.raises(ValueError, match=r"out\.jsonl:1: invalid JSON output"):
        write_results(tmp_path / "source.jsonl", target, [{"score": value}])
    assert list(read_positions(target)) == [{"position_id": "existing"}]
