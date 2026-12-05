"""Run the Stockfish position pipeline on Modal CPU workers."""

from dataclasses import asdict

import modal

from scripts.analyze_positions import (
    DEFAULT_INPUT,
    DEFAULT_OUTPUT,
    STOCKFISH_PACKAGE,
    SearchSettings,
    analyze_position,
    read_positions,
    stockfish,
    write_results,
)

app = modal.App("stockfish-analysis")
image = (
    modal.Image.from_registry("python:3.11-slim-bookworm")
    .apt_install(f"stockfish={STOCKFISH_PACKAGE}")
    .pip_install("python-chess==1.999")
    .add_local_python_source("scripts", copy=True)
)
defaults = SearchSettings()


@app.function(image=image, cpu=1, memory=512, max_containers=8, timeout=600, include_source=False)
def analyze_remote(record, settings):
    with stockfish() as engine:
        return analyze_position(record, engine, SearchSettings(**settings))


@app.local_entrypoint()
def main(
    input: str = str(DEFAULT_INPUT),
    output: str = str(DEFAULT_OUTPUT),
    depth: int = defaults.depth,
    recheck_depth: int = defaults.recheck_depth,
    nodes: int = 0,
    recheck_nodes: int = 0,
    multipv: int = defaults.multipv,
):
    settings = SearchSettings(depth, recheck_depth, nodes or None, recheck_nodes or None, multipv)

    def results():
        yield from analyze_remote.map(read_positions(input), kwargs={"settings": asdict(settings)})

    count = write_results(input, output, results())
    print(f"Wrote {count} analyzed positions to {output}")
