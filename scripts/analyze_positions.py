"""Analyze chess position JSONL locally with Stockfish."""

import argparse
from contextlib import contextmanager
from dataclasses import asdict, dataclass
import json
from pathlib import Path
import shutil
import tempfile

import chess
import chess.engine

STOCKFISH_VERSION = "15.1"
STOCKFISH_PACKAGE = "15.1-4"
DEFAULT_INPUT = Path("data/raw_positions.jsonl")
DEFAULT_OUTPUT = Path("data/analyzed_positions.jsonl")


@dataclass(frozen=True)
class SearchSettings:
    depth: int = 10
    recheck_depth: int = 14
    nodes: int | None = None
    recheck_nodes: int | None = None
    multipv: int = 0

    def __post_init__(self):
        if not 0 <= self.multipv <= 500:
            raise ValueError("MultiPV must be between 0 (all legal moves) and 500")
        if self.nodes is not None or self.recheck_nodes is not None:
            if self.nodes is None or self.recheck_nodes is None:
                raise ValueError("Node mode requires both --nodes and --recheck-nodes")
            if not 0 < self.nodes < self.recheck_nodes:
                raise ValueError("Recheck nodes must exceed positive screening nodes")
        elif not 0 < self.depth < self.recheck_depth:
            raise ValueError("Recheck depth must exceed positive screening depth")

    def limit(self, recheck=False):
        if self.nodes is not None:
            return chess.engine.Limit(nodes=self.recheck_nodes if recheck else self.nodes)
        return chess.engine.Limit(depth=self.recheck_depth if recheck else self.depth)


class InvalidEngineAnalysis(ValueError):
    pass


@contextmanager
def stockfish(command=None, eval_file=None):
    binary = command or shutil.which("stockfish") or "/usr/games/stockfish"
    engine = chess.engine.SimpleEngine.popen_uci(binary)
    try:
        if engine.id.get("name") != f"Stockfish {STOCKFISH_VERSION}":
            raise ValueError(f"Expected Stockfish {STOCKFISH_VERSION}, got {engine.id.get('name')!r}")
        options = {"Threads": 1, "Hash": 32}
        if eval_file:
            options["EvalFile"] = str(Path(eval_file).resolve())
        engine.configure(options)
        yield engine
    finally:
        engine.quit()


def pv_snapshots(analysis):
    snapshot = []
    for info in analysis:
        if "score" not in info or not info.get("pv"):
            continue
        if info.get("multipv", 1) == 1 and snapshot:
            yield snapshot
            snapshot = []
        snapshot.append(info)
    if snapshot:
        yield snapshot


def exact_pv_infos(board, engine, limit, count, root_moves):
    complete = []
    partial = []
    pending = []
    iteration_depth = 0
    with engine.analysis(
        board, limit, multipv=count, root_moves=root_moves, game=object()
    ) as analysis:
        for snapshot in pv_snapshots(analysis):
            depth = max(info.get("depth", 0) for info in snapshot)
            if depth > iteration_depth:
                complete = pending or complete
                pending = []
                iteration_depth = depth
            # Stockfish 15.1 can emit a full, unbounded snapshot at cutoff
            # even when the last iteration never completed. Discard earlier
            # snapshots from that same iteration as well.
            if limit.nodes is not None and any(info.get("nodes", 0) >= limit.nodes for info in snapshot):
                pending = []
                continue
            exact = [info for info in snapshot if not (info.get("lowerbound") or info.get("upperbound"))]
            if (
                [info.get("multipv", 1) for info in exact] == list(range(1, count + 1))
                and len({info.get("depth") for info in exact}) == 1
            ):
                pending = exact
            elif len(exact) >= len(partial):
                partial = exact
    return pending or complete or partial


def search(board, engine, limit, count, root_moves=None):
    infos = exact_pv_infos(board, engine, limit, count, root_moves)
    allowed = set(root_moves if root_moves is not None else board.legal_moves)
    if not infos:
        raise InvalidEngineAnalysis("incomplete_engine_lines")
    lines = []
    for info in infos:
        pv = info.get("pv")
        pov_score = info.get("score")
        if pv[0] not in allowed:
            raise InvalidEngineAnalysis("invalid_engine_line")
        try:
            variation = board.copy(stack=False)
            san = []
            for move in pv:
                if move not in variation.legal_moves:
                    raise ValueError("illegal move in PV")
                san.append(variation.san(move))
                variation.push(move)
        except ValueError as exc:
            raise InvalidEngineAnalysis("illegal_engine_pv") from exc
        allowed.remove(pv[0])
        lines.append((pov_score.pov(board.turn), pv[0], {
            "uci": pv[0].uci(),
            "san": san[0],
            "pv_uci": [move.uci() for move in pv],
            "pv_san": san,
            "depth": info.get("depth"),
        }))
    return sorted(lines, key=lambda line: line[0], reverse=True)


def build_move_ranks(analysis):
    """Top three engine moves plus a distinct mistake/blunder choice.

    Rank 4 is a choice label, not necessarily the fourth-best engine move.
    A move allowing forced mate can fill that slot when the best move avoids it.
    """
    candidates = analysis["candidates"]
    fields = ("uci", "san", "score_cp", "mate_in", "cp_loss")
    ranks = {
        str(rank): {key: candidate[key] for key in fields}
        for rank, candidate in enumerate(candidates[:3], 1)
    }
    mistakes = set(analysis["plausible_inferior_moves"])
    blunders = set(analysis["blunders"])
    for candidate in candidates[3:]:
        if candidate["uci"] in mistakes | blunders:
            ranks["4"] = {key: candidate[key] for key in fields}
            ranks["4"]["category"] = "blunder" if candidate["uci"] in blunders else "mistake"
            break
    else:
        if candidates and candidates[0]["mate_in"] is None:
            for candidate in candidates[3:]:
                if candidate["mate_in"] is not None and candidate["mate_in"] < 0:
                    ranks["4"] = {key: candidate[key] for key in fields}
                    ranks["4"]["category"] = "blunder"
                    break
    return ranks


def analyze_position(record, engine, settings):
    result = {
        "engine": engine.id["name"],
        "settings": asdict(settings),
        "score_perspective": "side_to_move",
        "side_to_move": None,
        "legal_move_count": None,
        "best_move": None,
        "second_best_move": None,
        "third_best_move": None,
        "plausible_inferior_moves": [],
        "blunders": [],
        "mate_moves": [],
        "candidates": [],
        "move_ranks": {},
        "flags": [],
        "ambiguous": False,
        "suitable": False,
    }
    output = {**record, "engine_analysis": result}
    flags = result["flags"]
    try:
        fen = record["fen"]
        if not isinstance(fen, str):
            raise ValueError("FEN must be a string")
        board = chess.Board(fen)
    except (KeyError, ValueError):
        flags.append("invalid_fen")
        return output
    if not board.is_valid():
        flags.append("invalid_board")
        return output
    legal_count = board.legal_moves.count()
    result["legal_move_count"] = legal_count
    result["side_to_move"] = chess.COLOR_NAMES[board.turn]
    if board.is_game_over():
        flags.append("terminal_position")
        return output

    count = min(settings.multipv or legal_count, legal_count)
    if count < legal_count:
        flags.append("candidate_limit")
    try:
        screen = search(board, engine, settings.limit(), count)
        final = search(
            board, engine, settings.limit(recheck=True), len(screen),
            root_moves=[move for _, move, _ in screen],
        )
    except InvalidEngineAnalysis as exc:
        flags.append(str(exc))
        return output
    if len(final) < count:
        flags.append("incomplete_engine_lines")

    best_score = final[0][0]
    for score, _, candidate in final:
        cp = score.score()
        loss = best_score.score() - cp if not (score.is_mate() or best_score.is_mate()) else None
        candidate.update(score_cp=cp, mate_in=score.mate(), cp_loss=loss)
        result["candidates"].append(candidate)
        if score.is_mate():
            result["mate_moves"].append(candidate["uci"])
        if loss is not None and 75 <= loss <= 150:
            result["plausible_inferior_moves"].append(candidate["uci"])
        if loss is not None and loss >= 250:
            result["blunders"].append(candidate["uci"])

    result["move_ranks"] = build_move_ranks(result)
    result["best_move"] = final[0][2]["uci"]
    if len(final) > 2:
        result["third_best_move"] = final[2][2]["uci"]
    if len(final) > 1:
        result["second_best_move"] = final[1][2]["uci"]
        if best_score == final[1][0]:
            flags.append("tied_best_moves")
    else:
        flags.append("no_second_best_move")
    if screen[0][1] != final[0][1]:
        flags.append("best_move_changed_on_recheck")
    if len({candidate["depth"] for candidate in result["candidates"]}) > 1:
        flags.append("mixed_recheck_depths")
    if best_score.is_mate():
        flags.append("forced_mate")
    else:
        if not result["plausible_inferior_moves"]:
            flags.append("no_plausible_inferior_move")
        if not result["blunders"]:
            flags.append("no_blunder")
    result["ambiguous"] = any(
        flag in flags for flag in ("tied_best_moves", "best_move_changed_on_recheck", "mixed_recheck_depths")
    )
    result["suitable"] = not any(flag != "candidate_limit" for flag in flags)
    return output


def reject_json_constant(token):
    raise ValueError(f"non-finite JSON number: {token}")


def read_positions(path):
    with Path(path).open(encoding="utf-8") as source:
        for line_number, line in enumerate(source, 1):
            if not line.strip():
                continue
            try:
                record = json.loads(line, parse_constant=reject_json_constant)
            except ValueError as exc:
                raise ValueError(f"{path}:{line_number}: invalid JSON: {exc}") from exc
            if not isinstance(record, dict):
                raise ValueError(f"{path}:{line_number}: expected a JSON object")
            yield record


def write_results(input_path, output_path, results):
    destination = Path(output_path)
    if Path(input_path).resolve() == destination.resolve():
        raise ValueError("Input and output paths must differ")
    destination.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    temp = tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=destination.parent, delete=False)
    temporary_path = Path(temp.name)
    try:
        with temp:
            for record in results:
                try:
                    line = json.dumps(record, ensure_ascii=False, allow_nan=False)
                except ValueError as exc:
                    raise ValueError(f"{destination}:{count + 1}: invalid JSON output: {exc}") from exc
                temp.write(line + "\n")
                count += 1
        temporary_path.replace(destination)
    finally:
        temporary_path.unlink(missing_ok=True)
    return count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--stockfish", help="Path to a Stockfish 15.1 executable")
    parser.add_argument("--eval-file", help="Optional absolute path to the packaged NNUE file")
    defaults = SearchSettings()
    parser.add_argument("--depth", type=int, default=defaults.depth)
    parser.add_argument("--recheck-depth", type=int, default=defaults.recheck_depth)
    parser.add_argument("--nodes", type=int)
    parser.add_argument("--recheck-nodes", type=int)
    parser.add_argument("--multipv", type=int, default=defaults.multipv, help="Candidate limit; 0 means all legal moves")
    args = parser.parse_args()
    try:
        settings = SearchSettings(args.depth, args.recheck_depth, args.nodes, args.recheck_nodes, args.multipv)
    except ValueError as exc:
        parser.error(str(exc))
    with stockfish(args.stockfish, args.eval_file) as engine:
        results = (analyze_position(record, engine, settings) for record in read_positions(args.input))
        count = write_results(args.input, args.output, results)
    print(f"Wrote {count} analyzed positions to {args.output}")


if __name__ == "__main__":
    main()
