#!/usr/bin/env python3
"""Sample chess puzzle positions from the public Lichess puzzle database.

The compressed CSV is streamed straight from https://database.lichess.org/
(or read from a local ``.csv`` / ``.csv.zst`` file) and never stored in full.
Each puzzle's FEN is the position *before* the opponent's setup move; the
exported FEN is the position *after* that move, i.e. the one to solve.

Sampling is reproducible: every puzzle gets a key derived from
``sha256(seed:puzzle_id)`` and each difficulty band keeps the valid, unique
positions with the smallest keys. The result therefore depends only on the
seed and the dataset contents, not on row order.
"""

from __future__ import annotations

import argparse
import contextlib
import csv
import hashlib
import heapq
import io
import json
import logging
import os
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Iterable, Iterator, Sequence

import chess

LICHESS_PUZZLE_URL = "https://database.lichess.org/lichess_db_puzzle.csv.zst"
PUZZLE_URL_TEMPLATE = "https://lichess.org/training/{puzzle_id}"
DEFAULT_BANDS: tuple[tuple[int, int], ...] = ((800, 1200), (1400, 1800), (2000, 2400))
DEFAULT_NUM_POSITIONS = 300
DEFAULT_SEED = 42
DEFAULT_OUTPUT = Path("data/raw_positions.jsonl")

log = logging.getLogger("sample_positions")


@dataclass(frozen=True)
class Band:
    low: int
    high: int

    def contains(self, rating: int) -> bool:
        return self.low <= rating <= self.high

    @property
    def label(self) -> str:
        return f"{self.low}-{self.high}"


@dataclass(frozen=True)
class Position:
    position_id: str
    fen: str
    puzzle_rating: int
    puzzle_solution_uci: list[str]
    themes: list[str]
    source_url: str
    setup_move_uci: str
    original_fen: str
    game_url: str
    opening_tags: list[str]
    rating_deviation: int | None
    popularity: int | None
    nb_plays: int | None
    difficulty_band: str

    def to_record(self) -> dict:
        return {
            "position_id": self.position_id,
            "fen": self.fen,
            "puzzle_rating": self.puzzle_rating,
            "puzzle_solution_uci": self.puzzle_solution_uci,
            "themes": self.themes,
            "source_url": self.source_url,
            "difficulty_band": self.difficulty_band,
            "setup_move_uci": self.setup_move_uci,
            "original_fen": self.original_fen,
            "game_url": self.game_url,
            "opening_tags": self.opening_tags,
            "rating_deviation": self.rating_deviation,
            "popularity": self.popularity,
            "nb_plays": self.nb_plays,
            "source_dataset": LICHESS_PUZZLE_URL,
        }


def sample_key(seed: int, puzzle_id: str) -> int:
    digest = hashlib.sha256(f"{seed}:{puzzle_id}".encode()).digest()
    return int.from_bytes(digest[:8], "big")


def _optional_int(value: str | None) -> int | None:
    try:
        return int(value) if value not in (None, "") else None
    except ValueError:
        return None


def parse_rating(row: dict) -> int | None:
    return _optional_int(row.get("Rating"))


def normalize_fen(board: chess.Board) -> str:
    """FEN without move counters, used to detect duplicate positions."""
    return " ".join(board.fen().split(" ")[:4])


def build_position(row: dict, band: Band) -> Position | None:
    """Apply the setup move and validate the puzzle. Returns None if invalid."""
    puzzle_id = (row.get("PuzzleId") or "").strip()
    rating = parse_rating(row)
    moves = (row.get("Moves") or "").split()
    if not puzzle_id or rating is None or len(moves) < 2:
        return None
    try:
        board = chess.Board(row.get("FEN") or "")
    except ValueError:
        return None
    if not board.is_valid():
        return None

    try:
        setup_move = chess.Move.from_uci(moves[0])
    except ValueError:
        return None
    if setup_move not in board.legal_moves:
        return None
    board.push(setup_move)
    if not board.is_valid() or board.is_game_over():
        return None
    if board.legal_moves.count() < 5:
        return None
    fen = board.fen()

    probe = board.copy(stack=False)
    for uci in moves[1:]:
        try:
            move = chess.Move.from_uci(uci)
        except ValueError:
            return None
        if move not in probe.legal_moves:
            return None
        probe.push(move)

    return Position(
        position_id=f"lichess_{puzzle_id}",
        fen=fen,
        puzzle_rating=rating,
        puzzle_solution_uci=moves[1:],
        themes=(row.get("Themes") or "").split(),
        source_url=PUZZLE_URL_TEMPLATE.format(puzzle_id=puzzle_id),
        setup_move_uci=moves[0],
        original_fen=row["FEN"],
        game_url=row.get("GameUrl") or "",
        opening_tags=(row.get("OpeningTags") or "").split(),
        rating_deviation=_optional_int(row.get("RatingDeviation")),
        popularity=_optional_int(row.get("Popularity")),
        nb_plays=_optional_int(row.get("NbPlays")),
        difficulty_band=band.label,
    )


class BandSampler:
    """Keeps the ``capacity`` unique valid positions with the smallest keys."""

    def __init__(self, band: Band, capacity: int):
        self.band = band
        self.capacity = capacity
        self._heap: list[tuple[int, str]] = []  # (-key, dedup_fen), max-heap on key
        self._by_fen: dict[str, tuple[int, Position]] = {}
        self._ids: set[str] = set()
        self.invalid = 0
        self.duplicates = 0

    def would_accept(self, key: int) -> bool:
        return self.capacity > 0 and (
            len(self._by_fen) < self.capacity or key < -self._heap[0][0]
        )

    def offer(self, key: int, row: dict) -> None:
        if not self.would_accept(key):
            return
        position = build_position(row, self.band)
        if position is None:
            self.invalid += 1
            return
        if position.position_id in self._ids:
            self.duplicates += 1
            return
        dedup = normalize_fen(chess.Board(position.fen))
        existing = self._by_fen.get(dedup)
        if existing is not None:
            self.duplicates += 1
            if existing[0] <= key:
                return
            self._remove(dedup)
        self._by_fen[dedup] = (key, position)
        self._ids.add(position.position_id)
        heapq.heappush(self._heap, (-key, dedup))
        while len(self._by_fen) > self.capacity:
            self._pop_largest()

    def _remove(self, dedup: str) -> None:
        self._ids.discard(self._by_fen.pop(dedup)[1].position_id)
        self._heap = [item for item in self._heap if item[1] != dedup]
        heapq.heapify(self._heap)

    def _pop_largest(self) -> None:
        _, dedup = heapq.heappop(self._heap)
        self._ids.discard(self._by_fen.pop(dedup)[1].position_id)

    def ranked(self) -> list[tuple[int, str, Position]]:
        return sorted((key, fen, pos) for fen, (key, pos) in self._by_fen.items())


def check_bands_disjoint(bands: Sequence[Band]) -> None:
    ordered = sorted(bands, key=lambda b: b.low)
    for prev, cur in zip(ordered, ordered[1:]):
        if cur.low <= prev.high:
            raise ValueError(f"rating bands {prev.label} and {cur.label} overlap")


def split_counts(total: int, num_bands: int) -> list[int]:
    base, extra = divmod(total, num_bands)
    return [base + (1 if i < extra else 0) for i in range(num_bands)]


def sample_positions(
    rows: Iterable[dict],
    num_positions: int = DEFAULT_NUM_POSITIONS,
    seed: int = DEFAULT_SEED,
    bands: Sequence[Band] = tuple(Band(*b) for b in DEFAULT_BANDS),
    max_rows: int | None = None,
) -> list[Position]:
    """Sample ``num_positions`` positions split evenly across ``bands``."""
    if num_positions < 0:
        raise ValueError("num_positions must be non-negative")
    check_bands_disjoint(bands)
    targets = split_counts(num_positions, len(bands))
    # A small buffer absorbs positions that later turn out to be duplicates of
    # positions already chosen for another band.
    samplers = [BandSampler(b, t + max(5, t // 10) if t else 0) for b, t in zip(bands, targets)]

    rows_read = 0
    for row in rows:
        if max_rows is not None and rows_read >= max_rows:
            break
        rows_read += 1
        rating = parse_rating(row)
        if rating is None:
            continue
        for sampler in samplers:
            if sampler.band.contains(rating):
                puzzle_id = (row.get("PuzzleId") or "").strip()
                sampler.offer(sample_key(seed, puzzle_id), row)
                break
        if rows_read % 500_000 == 0:
            log.info("read %d rows", rows_read)

    selected: list[Position] = []
    used_fens: set[str] = set()
    used_ids: set[str] = set()
    for sampler, target in zip(samplers, targets):
        chosen = 0
        for _, dedup, position in sampler.ranked():
            if chosen >= target:
                break
            if dedup in used_fens or position.position_id in used_ids:
                continue
            used_fens.add(dedup)
            used_ids.add(position.position_id)
            selected.append(position)
            chosen += 1
        log.info(
            "band %s: %d/%d positions (invalid skipped: %d, duplicates skipped: %d)",
            sampler.band.label, chosen, target, sampler.invalid, sampler.duplicates,
        )
        if chosen < target:
            log.warning("band %s only has %d of %d requested positions",
                        sampler.band.label, chosen, target)
    log.info("read %d rows total, selected %d positions", rows_read, len(selected))
    return selected


@contextlib.contextmanager
def open_text_stream(source: str) -> Iterator[IO[str]]:
    """Yield a text stream over the CSV, decompressing zstd on the fly."""
    is_url = source.startswith(("http://", "https://"))
    compressed = source.endswith(".zst")
    with contextlib.ExitStack() as stack:
        if is_url:
            import requests

            log.info("streaming %s", source)
            response = stack.enter_context(requests.get(source, stream=True, timeout=60))
            response.raise_for_status()
            response.raw.decode_content = True
            raw = response.raw
        else:
            raw = stack.enter_context(open(source, "rb"))
        if compressed:
            import zstandard

            raw = stack.enter_context(zstandard.ZstdDecompressor().stream_reader(raw))
        yield io.TextIOWrapper(raw, encoding="utf-8", newline="")


def iter_rows(source: str) -> Iterator[dict]:
    with open_text_stream(source) as text:
        yield from csv.DictReader(text)


def write_jsonl(positions: Iterable[Position], output: Path) -> int:
    output.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=output.parent, prefix=f".{output.name}.", suffix=".tmp")
    count = 0
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            for position in positions:
                fh.write(json.dumps(position.to_record(), ensure_ascii=False) + "\n")
                count += 1
        os.replace(tmp_name, output)
    except BaseException:
        Path(tmp_name).unlink(missing_ok=True)
        raise
    return count


def parse_band(text: str) -> Band:
    try:
        low, high = (int(part) for part in text.split("-"))
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"band must look like 800-1200, got {text!r}") from exc
    if low > high:
        raise argparse.ArgumentTypeError(f"band low > high: {text!r}")
    return Band(low, high)


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("-n", "--num-positions", type=int, default=DEFAULT_NUM_POSITIONS,
                        help="total positions to sample, split evenly across bands (default: %(default)s)")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED,
                        help="random seed for reproducible sampling (default: %(default)s)")
    parser.add_argument("--source", default=LICHESS_PUZZLE_URL,
                        help="URL or local path of the puzzle CSV (.csv or .csv.zst) (default: %(default)s)")
    parser.add_argument("-o", "--output", type=Path, default=DEFAULT_OUTPUT,
                        help="output JSONL path (default: %(default)s)")
    parser.add_argument("--band", dest="bands", type=parse_band, action="append",
                        help="rating band LOW-HIGH, inclusive; repeatable (default: 800-1200 1400-1800 2000-2400)")
    parser.add_argument("--max-rows", type=int, default=None,
                        help="stop after reading this many CSV rows (for quick smoke tests)")
    parser.add_argument("--allow-partial", action="store_true",
                        help="write the output even if some band has fewer positions than requested")
    parser.add_argument("-v", "--verbose", action="store_true")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_arg_parser().parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")
    bands = args.bands or [Band(*b) for b in DEFAULT_BANDS]
    try:
        check_bands_disjoint(bands)
    except ValueError as exc:
        build_arg_parser().error(str(exc))
    positions = sample_positions(
        iter_rows(args.source),
        num_positions=args.num_positions,
        seed=args.seed,
        bands=bands,
        max_rows=args.max_rows,
    )
    short = len(positions) < args.num_positions
    if short and not args.allow_partial:
        log.error("only %d of %d positions sampled; not writing %s (use --allow-partial to write anyway)",
                  len(positions), args.num_positions, args.output)
        return 1
    count = write_jsonl(positions, args.output)
    log.info("wrote %d positions to %s", count, args.output)
    return 1 if short else 0


if __name__ == "__main__":
    sys.exit(main())
