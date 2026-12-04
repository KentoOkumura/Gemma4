"""The four-worker authorization never permits a worker001 dispatch."""

import importlib
from pathlib import Path

import pytest


def test_four_worker_runner_rejects_worker001_before_any_side_effect(monkeypatch):
    root = Path(__file__).resolve().parents[3]
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    monkeypatch.syspath_prepend(str(root / "studies/exp005_implementation"))
    runner = importlib.import_module("run_corpus_four_20261025")
    monkeypatch.setattr(runner.old.chain, "prepare", lambda kind: pytest.fail("Cannot prepare 001"))
    state = {"jobs": {}}
    with pytest.raises(AssertionError):
        runner.dispatch(None, state, "data_worker_001", 7)
    assert state == {"jobs": {}}
