"""The local queue never resubmits ambiguous or currently active Kaggle jobs."""

import importlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture
def queue(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(ROOT / "studies/exp005_implementation"))
    module = importlib.import_module("run_adapter_partitions_20261107")
    monkeypatch.setattr(module, "STATE", tmp_path / "execution.json")
    monkeypatch.setattr(module.run.execution, "record", lambda *a, **k: None)
    monkeypatch.setattr(
        module.run.execution, "make", lambda *a, **k: pytest.fail("Unexpected push")
    )
    return module


@pytest.mark.parametrize("phase", ["dispatching", "dispatch_requires_inspection"])
def test_uncertain_push_cannot_repeat(queue, phase):
    state = {"phase": "running", "jobs": [dict(kind="one", phase=phase)]}
    with pytest.raises(RuntimeError, match="never dispatch again"):
        queue.cycle(state, {})


@pytest.mark.parametrize("status", ["RUNNING", "QUEUED", "UNKNOWN"])
def test_active_or_unconfirmed_job_prevents_next_push(queue, monkeypatch, status):
    state = {
        "phase": "running",
        "jobs": [dict(kind="one", phase="submitted"), dict(kind="two", phase="pending")],
    }
    monkeypatch.setattr(
        queue,
        "inspect",
        lambda job: {"matches_latest_version": True, "version_status": {"status": status}},
    )
    queue.cycle(state, {})
    assert state["jobs"][1]["phase"] == "pending"


def test_output_publication_failure_does_not_repush_or_start_next(queue, monkeypatch):
    state = {
        "phase": "running",
        "jobs": [dict(kind="one", phase="submitted"), dict(kind="two", phase="pending")],
    }
    monkeypatch.setattr(
        queue,
        "inspect",
        lambda job: {"matches_latest_version": True, "version_status": {"status": "COMPLETE"}},
    )

    def not_ready(*args):
        raise RuntimeError("Evidence download failed")

    monkeypatch.setattr(queue, "completed_evidence", not_ready)
    queue.cycle(state, {})
    assert state["jobs"][0]["phase"] == "publishing"
    assert state["jobs"][0]["publication_read_failures"] == 1
    assert state["jobs"][1]["phase"] == "pending"


def test_changed_version_halts_dispatch(queue, monkeypatch):
    state = {"phase": "running", "jobs": [dict(kind="one", phase="running")]}
    monkeypatch.setattr(queue, "inspect", lambda job: {"matches_latest_version": False})
    with pytest.raises(AssertionError, match="Unexpected version"):
        queue.cycle(state, {})


def test_new_job_refreshes_package_before_single_push(queue, monkeypatch, tmp_path):
    calls = []
    proof = {"one": {"metadata": {"code_file": "notebook.ipynb"}, "sha256": "fixed"}}
    monkeypatch.setattr(queue, "packages", lambda kind: calls.append("package:" + kind))
    monkeypatch.setattr(queue, "ensure_unused_kernel", lambda kernel: calls.append("absent"))
    monkeypatch.setattr(queue, "record_summary", lambda state: None)

    def make(*args):
        calls.append("push")
        return SimpleNamespace(stdout="Kernel version 1 successfully pushed")

    monkeypatch.setattr(
        queue,
        "run",
        SimpleNamespace(
            EXP=tmp_path,
            prior=SimpleNamespace(SOURCE=tmp_path / "source.py", ART=tmp_path),
            now=lambda: "now",
            sha=lambda path: "fixed",
            read=lambda fn, timeout: fn(),
            load=lambda path: (
                {"machine_shape": "NvidiaL4"} if path.name == "kernel-metadata.json" else proof
            ),
            execution=SimpleNamespace(
                kaggle=lambda *args: SimpleNamespace(
                    stdout='[{"resource":"GPU","remaining":"1h"}]'
                ),
                save=lambda path, value: path.write_text(json.dumps(value)),
                make=make,
                record=lambda *args: None,
                verify_remote_metadata=lambda *args: calls.append("metadata"),
            ),
        ),
    )
    state = {"phase": "running", "jobs": [dict(kind="one", kernel="owner/one", phase="pending")]}
    queue.cycle(state, {"source_sha256": "fixed", "config_sha256": "fixed"})
    assert calls == ["absent", "package:one", "push", "metadata"]
    assert state["jobs"][0]["phase"] == "submitted"
    monkeypatch.setattr(
        queue,
        "inspect",
        lambda job: {
            "matches_latest_version": True,
            "version_status": {"status": "RUNNING"},
        },
    )
    queue.cycle(state, {})
    assert calls.count("push") == 1
