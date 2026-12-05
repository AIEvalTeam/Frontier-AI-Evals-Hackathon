from contextlib import nullcontext
from unittest.mock import Mock

from scripts import modal_analysis
from scripts.analyze_positions import SearchSettings


def test_modal_worker_uses_shared_pipeline_without_credentials(monkeypatch):
    engine = object()
    record = {"position_id": "test"}
    settings = SearchSettings(depth=6, recheck_depth=9)
    expected = {**record, "engine_analysis": {}}
    analyze = Mock(return_value=expected)
    monkeypatch.setattr(modal_analysis, "stockfish", lambda: nullcontext(engine))
    monkeypatch.setattr(modal_analysis, "analyze_position", analyze)

    assert modal_analysis.analyze_remote.local(record, vars(settings)) == expected
    analyze.assert_called_once_with(record, engine, settings)
