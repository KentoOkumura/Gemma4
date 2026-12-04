from __future__ import annotations

import copy
import json
import os
import runpy
import select
import subprocess
import sys
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest
import requests
import yaml

EXP = Path(__file__).resolve().parents[1]
NB = runpy.run_path(str(EXP / f"{EXP.name}_inference.py"), run_name="failure_capture_tests")


def settings():
    return {
        "enabled": True,
        "health_timeout_seconds": 2,
        "stack_signal": "SIGUSR2",
        "stack_flush_seconds": 0.2,
        "gpu_snapshot_timeout_seconds": 1,
    }


def test_capture_preserves_full_task_selection_and_diagnostic_separation(tmp_path, monkeypatch):
    config = yaml.safe_load((EXP / "config.yaml").read_text())
    config["runtime"]["raw_call_diagnostic"]["enabled"] = False
    config["runtime"]["server_failure_capture"] = {
        **settings(),
        "plugin_sha256": NB["sha256_file"](EXP / "server_failure_capture.py"),
    }
    monkeypatch.setenv("EXP004_RAW_CAPTURE_DIR", "unused")
    monkeypatch.setenv("EXP004_RAW_CAPTURE_SOURCE_SHA256", "unused")
    monkeypatch.setenv("EXP004_SERVER_CAPTURE_CONFIG", "unused")
    tasks = [SimpleNamespace(instance_id=str(i)) for i in range(129)]
    assert NB["select_generation_tasks"](config, tasks) is tasks
    options = NB["configure_raw_capture"](config, EXP, tmp_path)
    assert options.pop("extra_args") == [
        "--tool-parser-plugin",
        str(EXP / "server_failure_capture.py"),
    ]
    assert options == config["runtime"]["vllm"]
    metrics = {"evidence": {"diagnostics": {"old": True}}}
    NB["evaluation_proof"](metrics, config)["new"] = True
    assert metrics["evidence"]["diagnostics"] == {"old": True}
    with pytest.raises(RuntimeError, match="did not install"):
        NB["verify_raw_capture_started"](config, tmp_path)


@pytest.mark.parametrize("outcome", [200, 503, "timeout"])
def test_health_records_original_single_check_semantics(tmp_path, monkeypatch, outcome):
    calls = []
    captures = []

    def get(url, timeout):
        calls.append((url, timeout))
        if outcome == "timeout":
            raise requests.Timeout("sentinel")
        return SimpleNamespace(status_code=outcome)

    monkeypatch.setattr(requests, "get", get)
    function = NB["recorded_server_health"]
    monkeypatch.setitem(
        function.__globals__, "capture_server_failure", lambda *args: captures.append(True)
    )
    server = SimpleNamespace(
        health_url="http://127.0.0.1:8000/health", process=SimpleNamespace(poll=lambda: None)
    )
    config = {"runtime": {"server_failure_capture": settings()}}
    assert function(server, config, tmp_path) is (outcome == 200)
    assert calls == [(server.health_url, 2)]
    assert bool(captures) is (outcome != 200)
    row = json.loads((tmp_path / "server_health.jsonl").read_text())
    assert row["process_returncode"] is None
    if outcome == "timeout":
        assert row["error_type"] == "Timeout"
    else:
        assert row["http_status"] == outcome


def test_failure_snapshot_dumps_blocked_child_stack_and_rejects_stale_pid(tmp_path, monkeypatch):
    raw = tmp_path / "raw_calls"
    code = (
        "import runpy; from pathlib import Path; "
        f"m=runpy.run_path({str(EXP / 'server_failure_capture.py')!r}); "
        f"m['install_stack_capture']({str(raw)!r}, 'SIGUSR2'); "
        "print('ready', flush=True)\nwhile True: pass\n"
    )
    env = dict(os.environ)
    env.pop("EXP004_SERVER_CAPTURE_CONFIG", None)
    process = subprocess.Popen(
        [sys.executable, "-c", code], stdout=subprocess.PIPE, text=True, env=env
    )
    try:
        assert select.select([process.stdout], [], [], 10)[0]
        assert process.stdout.readline().strip() == "ready"
        monkeypatch.setattr(
            subprocess,
            "run",
            lambda *a, **k: SimpleNamespace(returncode=0, stdout="gpu snapshot", stderr=""),
        )
        server = SimpleNamespace(process=process)
        NB["capture_server_failure"](server, settings(), tmp_path)
        proof = json.loads((tmp_path / "server_failure.json").read_text())
        assert proof["processes"][0]["stack_requested"]
        assert "<string>" in next(raw.glob("server-stack-*.log")).read_text()
        marker_path = next(raw.glob("server-capture-*.json"))
        marker = json.loads(marker_path.read_text())
        marker["start_ticks"] = "wrong"
        marker_path.write_text(json.dumps(marker))
        NB["capture_server_failure"](server, settings(), tmp_path)
        proof = json.loads((tmp_path / "server_failure.json").read_text())
        assert not proof["processes"][0]["stack_requested"]
        assert "no longer belongs" in proof["processes"][0]["capture_error"]
        NB["seal_server_capture"](tmp_path)
        sealed = json.loads((tmp_path / "raw_calls_sha256.json").read_text())
        assert all(NB["sha256_file"](raw / name) == digest for name, digest in sealed.items())
    finally:
        process.terminate()
        process.wait(timeout=5)


def old_checkpoint(tmp_path):
    root = tmp_path / "old"
    root.mkdir()
    contract = {
        "source_sha256": "old-source",
        "config_sha256": "old-config",
        "model": "fixed",
        "task_ids": ["one", "two"],
    }
    NB["initialize_checkpoint"](root, contract)
    task = SimpleNamespace(instance_id="one", repo="repo")
    directory = NB["begin_attempt"](root, task)
    NB["atomic_json"](
        directory / "result.json",
        {"instance_id": "one", "repo": "repo", "state": "finished", "resolved": False},
    )
    NB["seal_checkpoint"](root)
    upgrade = {
        **{key: contract[key] for key in ("source_sha256", "config_sha256")},
        "manifest_sha256": NB["sha256_file"](root / "manifest.json"),
    }
    current = {**contract, "source_sha256": "recording-source", "config_sha256": "recording-config"}
    return root, current, upgrade


@pytest.mark.parametrize("change", [None, "model", "unapproved", "tampered"])
def test_recording_only_resume_preserves_first_results_and_rejects_changes(tmp_path, change):
    previous, current, upgrade = old_checkpoint(tmp_path)
    target = tmp_path / "current"
    target.mkdir()
    sealed = NB["checkpoint_inventory"](previous)
    if change == "model":
        current["model"] = "different"
    elif change == "unapproved":
        upgrade = None
    elif change == "tampered":
        next(previous.rglob("result.json")).write_text("{}")
    if change:
        with pytest.raises(ValueError):
            NB["initialize_checkpoint"](target, current, previous, upgrade)
    else:
        NB["initialize_checkpoint"](target, current, previous, upgrade)
        assert NB["checkpoint_inventory"](target) == sealed
        manifest = json.loads((target / "manifest.json").read_text())
        assert (
            manifest["resume_history"][0]["previous_manifest_sha256"] == upgrade["manifest_sha256"]
        )
        assert manifest["contract"] == current
        assert (
            NB["primary_record"](target, SimpleNamespace(instance_id="one", repo="repo"))["state"]
            == "finished"
        )
        assert (
            NB["primary_record"](target, SimpleNamespace(instance_id="two", repo="repo"))["state"]
            == "unattempted"
        )


def test_resume_archive_requires_pinned_bytes_and_safe_paths(tmp_path):
    previous, _, upgrade = old_checkpoint(tmp_path)
    archive = tmp_path / "resume.zip"
    with zipfile.ZipFile(archive, "w") as handle:
        for path in previous.rglob("*"):
            if path.is_file():
                handle.write(path, path.relative_to(previous))
    config = {
        "runtime": {
            "resume_dir": "restored",
            "resume_checkpoint": {
                **upgrade,
                "archive": archive.name,
                "archive_sha256": NB["sha256_file"](archive),
            },
        }
    }
    restored = Path(NB["restore_resume_archive"](config, tmp_path))
    assert NB["checkpoint_inventory"](restored) == NB["checkpoint_inventory"](previous)
    damaged = copy.deepcopy(config)
    damaged["runtime"]["resume_checkpoint"]["archive_sha256"] = "wrong"
    with pytest.raises(ValueError, match="archive SHA"):
        NB["restore_resume_archive"](damaged, tmp_path)
    with zipfile.ZipFile(archive, "w") as handle:
        handle.writestr("../escape", "bad")
    config["runtime"]["resume_dir"] = "unsafe"
    config["runtime"]["resume_checkpoint"]["archive_sha256"] = NB["sha256_file"](archive)
    with pytest.raises(ValueError, match="Unsafe"):
        NB["restore_resume_archive"](config, tmp_path)


@pytest.mark.parametrize("changed", [None, "inventory", "result"])
def test_dataset_resume_requires_the_complete_pinned_inventory(tmp_path, changed):
    previous, _, upgrade = old_checkpoint(tmp_path)
    inventory = {
        str(path.relative_to(previous)): NB["sha256_file"](path)
        for path in previous.rglob("*")
        if path.is_file()
    }
    path = tmp_path / "files.json"
    path.write_text(json.dumps(inventory))
    config = {
        "runtime": {
            "resume_checkpoint": {
                "dataset_dir": str(previous),
                "file_inventory": path.name,
                "file_inventory_sha256": NB["sha256_file"](path),
                "manifest_sha256": upgrade["manifest_sha256"],
            }
        }
    }
    if changed == "inventory":
        path.write_text("{}")
    elif changed == "result":
        next(previous.rglob("result.json")).write_text("{}")
    if changed:
        with pytest.raises(ValueError, match="SHA mismatch"):
            NB["restore_resume_archive"](config, tmp_path)
    else:
        assert NB["restore_resume_archive"](config, tmp_path) == str(previous)
