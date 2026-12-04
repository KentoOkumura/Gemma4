"""Regression tests for the actual same-file failure and deadline readout."""

import importlib
import json
import os
from pathlib import Path

import pytest

EXP = Path(__file__).resolve().parents[1]


@pytest.fixture(params=["comparison_runtime", EXP.name + "_inference"])
def runtime(request, monkeypatch):
    monkeypatch.syspath_prepend(str(EXP))
    return importlib.import_module(request.param)


@pytest.mark.parametrize("layout", ["same", "separate", "symlink", "hardlink", "missing"])
def test_preserve_log_when_official_stop_deletes_live_file(runtime, tmp_path, layout):
    output = tmp_path / "comparison"
    output.mkdir()
    destination = output / "vllm.log"
    live = destination if layout == "same" else tmp_path / "live.log"
    if layout != "missing":
        live.write_text("server evidence\n")
    if layout == "symlink":
        destination.symlink_to(live)
    elif layout == "hardlink":
        os.link(live, destination)

    class Server:
        log_path = live
        stopped = False

        def stop(self):
            self.stopped = True
            live.unlink(missing_ok=True)

    server = Server()
    runtime.stop_server_preserving_log(server, output)
    assert server.stopped
    if layout != "missing":
        assert destination.read_text() == "server evidence\n"
    assert not list(output.glob("vllm-log-*"))


def test_stop_failure_still_preserves_log_and_seals_new_partial_result(runtime, tmp_path):
    output = tmp_path / "comparison"
    output.mkdir()
    live = output / "vllm.log"
    live.write_text("last log")
    (output / "paired_results.json").write_text('{"partial": true}')

    class Server:
        log_path = live

        def stop(self):
            live.unlink()
            raise RuntimeError("stop failure")

    with pytest.raises(RuntimeError, match="stop failure"):
        runtime.finalize_comparison(Server(), output)
    assert live.read_text() == "last log"
    manifest = json.loads((output / "comparison_sha256.json").read_text())
    assert "paired_results.json" in manifest
    assert "vllm.log" not in manifest


def test_unattempted_adapter_is_not_zero_success_or_regression(runtime):
    base = [{"instance_id": "a", "state": "completed", "resolved": True}]
    adapter = [{"instance_id": "a", "state": "unattempted", "resolved": False}]
    value = runtime.comparison_readout(base, adapter, ["a"])
    assert value["denominator"] == 1 and not value["execution_complete"]
    assert value["base_resolved"] == 1 and value["adapter_resolved"] is None
    assert value["regressed"] is None and value["improved"] is None
    assert value["missing_ids"] == ["a"] and value["execution_error_ids"] == []
    assert value["completed_tasks"] == {"base": 1, "adapter": 0}


def test_completed_comparison_preserves_paired_counts(runtime):
    base = [
        {"instance_id": "a", "state": "completed", "resolved": True},
        {"instance_id": "b", "state": "completed", "resolved": False},
    ]
    adapter = [
        {"instance_id": "a", "state": "completed", "resolved": False},
        {"instance_id": "b", "state": "completed", "resolved": True},
    ]
    value = runtime.comparison_readout(base, adapter, ["a", "b"])
    assert value["execution_complete"]
    assert value["base_resolved"] == value["adapter_resolved"] == 1
    assert value["improved"] == value["regressed"] == 1


def test_real_errors_are_distinguished_from_unattempted_tasks(runtime):
    value = runtime.comparison_readout(
        [{"instance_id": "a", "state": "error", "resolved": False}], [], ["a"]
    )
    assert value["execution_error_ids"] == value["missing_ids"] == ["a"]
    assert not value["execution_complete"]
