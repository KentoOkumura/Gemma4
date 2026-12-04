from __future__ import annotations

import hashlib
import importlib
import importlib.util
import json
import sys
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

EXPERIMENT = Path(__file__).resolve().parents[1]


def load(name, monkeypatch):
    monkeypatch.syspath_prepend(str(EXPERIMENT))
    spec = importlib.util.spec_from_file_location("capacity_" + name, EXPERIMENT / (name + ".py"))
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


@pytest.mark.parametrize(
    ("remote", "expected"),
    [("CANCEL_ACKNOWLEDGED", "CANCELED"), ("CANCEL_REQUESTED", "CANCEL_REQUESTED")],
)
def test_cancel_acknowledgement_is_terminal_but_request_is_not(monkeypatch, remote, expected):
    execution = load("run_execution", monkeypatch)
    api = SimpleNamespace(
        authenticate=lambda: None,
        kernels_status=lambda kernel: SimpleNamespace(status="KernelWorkerStatus." + remote),
    )
    monkeypatch.setitem(
        sys.modules, "kaggle.api.kaggle_api_extended", SimpleNamespace(KaggleApi=lambda: api)
    )
    assert execution.kaggle_kernel_state("owner/target") == expected


def preparation_fixture(tmp_path, monkeypatch):
    preparation = load("prepare_external_dependencies", monkeypatch)
    settings = yaml.safe_load((EXPERIMENT / "config.yaml").read_text())
    settings["external_data"]["dependency_preparation_source_sha256"] = settings["external_data"][
        "dependency_preparation_next_source_sha256"
    ]
    for key in (
        "dependency_python_cache_dir",
        "dependency_git_cache_dir",
        "dependency_command_cache_dir",
    ):
        settings["external_data"][key] = str(tmp_path / key)
    settings["external_data"]["dependency_start_min_free_bytes"] = 0
    source = tmp_path / "source"
    source.mkdir()
    (source / "input_manifest.json").write_text(
        json.dumps(
            {
                "revision": settings["external_data"]["revision"],
                "files": {},
            }
        )
    )
    (source / "ancestry.json").write_text("{}")
    (source / "public_tasks.jsonl").write_text("")
    tasks = [{"instance_id": name, "install_config": {}} for name in ("one", "two")]
    (source / "tasks.jsonl").write_text("".join(json.dumps(task) + "\n" for task in tasks))
    monkeypatch.setattr(preparation, "split_tasks", lambda *args: {"tasks": tasks})
    return preparation, settings, source


def test_running_command_is_killed_when_disk_reserve_is_reached(tmp_path, monkeypatch):
    preparation = load("prepare_external_dependencies", monkeypatch)
    monkeypatch.setenv("EXP005_DEPENDENCY_MIN_FREE_BYTES", "1024")
    monkeypatch.setenv("EXP005_DEPENDENCY_DISK_PATH", str(tmp_path))
    monkeypatch.setattr(preparation.shutil, "disk_usage", lambda path: SimpleNamespace(free=0))
    with pytest.raises(preparation.DependencyCapacityReached):
        preparation.dependency_run(None, [sys.executable, "-c", "import time; time.sleep(30)"])


def test_part_size_checkpoint_resumes_without_repeating_completed_tasks(tmp_path, monkeypatch):
    preparation, settings, source = preparation_fixture(tmp_path, monkeypatch)
    settings["external_data"]["dependency_part_max_bytes"] = 2000
    attempted = []

    def prepared(task, config, original, output, *args):
        attempted.append(task["instance_id"])
        wheel = output / "wheels" / task["instance_id"] / "fixed.whl"
        wheel.parent.mkdir(parents=True)
        wheel.write_bytes(b"x" * 3000)
        return {
            "instance_id": task["instance_id"],
            "ready": True,
            "files": {str(wheel.relative_to(output)): preparation.file_sha(wheel)},
        }

    monkeypatch.setattr(preparation, "prepare_one", prepared)
    partial = preparation.materialize(settings, tmp_path / "part1", source_inputs=source)
    assert partial["processed_issues"] == 1 and not partial["execution_finished"]
    assert partial["next_task"] == "two" and "part size" in partial["stop_reason"]
    assert not (tmp_path / "part1/dependency_receipts/two.json").exists()
    attempted.clear()
    completed = preparation.materialize(
        settings, tmp_path / "part2", source_inputs=source, resume_inputs=[tmp_path / "part1"]
    )
    assert completed["execution_finished"] and attempted == ["two"]


def test_capacity_interruption_does_not_exclude_a_task_or_keep_partial_wheels(
    tmp_path, monkeypatch
):
    preparation, settings, source = preparation_fixture(tmp_path, monkeypatch)
    output = tmp_path / "part"

    def interrupted(task, *args):
        partial = output / "wheels" / task["instance_id"]
        partial.mkdir(parents=True)
        (partial / "incomplete.whl").write_bytes(b"incomplete")
        raise preparation.DependencyCapacityReached("disk reserve reached")

    monkeypatch.setattr(preparation, "prepare_one", interrupted)
    result = preparation.materialize(settings, output, source_inputs=source)
    assert result["processed_issues"] == 0 and result["next_task"] == "one"
    assert not result["execution_finished"]
    assert not (output / "dependency_receipts/one.json").exists()
    assert not (output / "wheels/one").exists()


def test_zero_exit_log_disconnect_reconnects_without_downloading_unfinished_outputs(
    tmp_path, monkeypatch
):
    execution = load("run_execution", monkeypatch)
    downloads = importlib.import_module("kaggle_outputs")
    monkeypatch.setattr(execution, "ARTIFACTS", tmp_path)
    monkeypatch.setattr(execution, "config", lambda: {"runtime": {"kaggle_log_retry_seconds": 0}})
    logs = iter(
        [
            "Log stream connection failed 5 times with no new data; giving up.",
            '{"dependency_execution_finished": false, "manifest_sha256": "verified"}',
        ]
    )
    observed = []
    monkeypatch.setattr(execution, "monitor_notebook_log", lambda *args: next(logs))
    monkeypatch.setattr(execution, "kaggle_kernel_state", lambda kernel: "RUNNING")
    monkeypatch.setattr(execution.time, "sleep", lambda delay: observed.append("retry"))
    monkeypatch.setattr(
        downloads, "download_artifacts", lambda *args, **kwargs: observed.append("download")
    )
    execution.wait_notebook_artifacts(
        "dependencies",
        "kentookumura/test",
        4,
        tmp_path / "log",
        tmp_path / "output",
        "artifacts/input_manifest.json",
    )
    assert observed == ["retry", "download"]


def test_empty_kaggle_output_is_not_marked_as_downloaded(tmp_path, monkeypatch):
    downloads = load("kaggle_outputs", monkeypatch)
    kaggle_api = importlib.import_module("kaggle.api.kaggle_api_extended")
    client = SimpleNamespace(
        kernels=SimpleNamespace(
            kernels_api_client=SimpleNamespace(
                list_kernel_session_output=lambda request: SimpleNamespace(
                    files=[], next_page_token=None
                ),
            )
        )
    )
    api = SimpleNamespace(
        authenticate=lambda: None,
        _set_paging=lambda *args: None,
        build_kaggle_client=lambda: nullcontext(client),
    )
    monkeypatch.setattr(kaggle_api, "KaggleApi", lambda: api)
    marker = tmp_path / "artifacts_download_complete"
    marker.write_text("old invalid marker")
    with pytest.raises(downloads.ArtifactsNotReady):
        downloads.download_artifacts(
            "kentookumura/test", tmp_path, required_files=["artifacts/input_manifest.json"]
        )
    assert not marker.exists()


def test_immutable_kernel_checkpoint_is_located_by_manifest_hash(tmp_path, monkeypatch):
    inputs = load("dependency_inputs", monkeypatch)
    mounted = tmp_path / "notebooks/owner/checkpoint/artifacts/checkpoint"
    mounted.mkdir(parents=True)
    manifest = mounted / "input_manifest.json"
    manifest.write_text('{"files": {}}')
    nominal = str(tmp_path / "different-mount-layout")
    settings = {
        "external_data": {
            "dependency_metadata_transport": {"input_root": str(tmp_path)},
            "dependency_part_manifests": {
                nominal: hashlib.sha256(manifest.read_bytes()).hexdigest()
            },
        }
    }
    assert inputs.dependency_part_root(settings, nominal) == mounted
    manifest.write_text('{"files": {"changed": "sha"}}')
    with pytest.raises(ValueError, match="checkpoint is not attached"):
        inputs.dependency_part_root(settings, nominal)


def test_selected_output_download_never_fetches_large_wheels(tmp_path, monkeypatch):
    downloads = load("kaggle_outputs", monkeypatch)
    kaggle_api = importlib.import_module("kaggle.api.kaggle_api_extended")
    requests = importlib.import_module("requests")
    name = "artifacts/checkpoint/input_manifest.json"
    files = [
        SimpleNamespace(file_name="artifacts/checkpoint/large.whl", url="large"),
        SimpleNamespace(file_name=name, url="manifest"),
    ]
    client = SimpleNamespace(
        kernels=SimpleNamespace(
            kernels_api_client=SimpleNamespace(
                list_kernel_session_output=lambda request: SimpleNamespace(
                    files=files, next_page_token=None
                )
            )
        )
    )
    api = SimpleNamespace(
        authenticate=lambda: None,
        _set_paging=lambda *args: None,
        build_kaggle_client=lambda: nullcontext(client),
    )
    monkeypatch.setattr(kaggle_api, "KaggleApi", lambda: api)
    observed = []

    def get(url, **kwargs):
        observed.append(url)
        assert url == "manifest"
        return nullcontext(
            SimpleNamespace(
                raise_for_status=lambda: None, iter_content=lambda **kwargs: [b'{"files": {}}']
            )
        )

    monkeypatch.setattr(
        requests, "Session", lambda: SimpleNamespace(mount=lambda *args: None, get=get)
    )
    downloads.download_artifacts(
        "kentookumura/test", tmp_path, required_files=[name], selected_files=[name]
    )
    assert observed == ["manifest"]
    assert (tmp_path / "selected_artifacts_complete").is_file()
    assert not (tmp_path / "artifacts_download_complete").exists()
    assert not (tmp_path / "artifacts/checkpoint/large.whl").exists()


def test_checkpoint_requires_all_files_verified_on_kaggle(tmp_path, monkeypatch):
    execution = load("run_execution", monkeypatch)
    manifest = tmp_path / "input_manifest.json"
    manifest.write_text('{"files": {"large.whl": "fixed-sha"}}')
    expected = hashlib.sha256(manifest.read_bytes()).hexdigest()
    receipt = {"all_files_verified": True, "manifest_sha256": expected, "verified_files": 1}
    proof = tmp_path / "verification.json"
    proof.write_text(json.dumps(receipt))
    execution.verify_checkpoint_receipt(tmp_path, expected)
    assert not (tmp_path / "large.whl").exists()
    receipt["verified_files"] = 0
    proof.write_text(json.dumps(receipt))
    with pytest.raises(ValueError, match="incomplete"):
        execution.verify_checkpoint_receipt(tmp_path, expected)
    receipt["verified_files"] = 1
    proof.write_text(json.dumps(receipt))
    manifest.write_text('{"files": {}}')
    with pytest.raises(ValueError, match="manifest changed"):
        execution.verify_checkpoint_receipt(tmp_path, expected)


@pytest.mark.parametrize("terminal", ["COMPLETE", "ERROR"])
def test_open_log_stream_is_released_only_after_terminal_remote_state(
    tmp_path, monkeypatch, terminal
):
    execution = load("run_execution", monkeypatch)
    monkeypatch.setattr(execution, "ARTIFACTS", tmp_path)
    monkeypatch.setattr(
        execution, "config", lambda: {"runtime": {"kaggle_log_status_interval_seconds": 0}}
    )
    states = iter(["UNKNOWN", "RUNNING", terminal])
    observed, stopped = [], []

    def state(kernel):
        value = next(states)
        observed.append(value)
        return value

    class OpenStream:
        pid = 12345

        def poll(self):
            return 0 if stopped else None

        def wait(self, timeout):
            if not stopped:
                raise execution.subprocess.TimeoutExpired("log-reader", timeout)
            return 0

    monkeypatch.setattr(execution, "kaggle_kernel_state", state)
    monkeypatch.setattr(execution.subprocess, "Popen", lambda *args, **kwargs: OpenStream())
    monkeypatch.setattr(execution.os, "killpg", lambda pid, sig: stopped.append(pid))
    assert execution.monitor_notebook_log("deps_saved_004", "owner/test", 1, tmp_path / "log") == ""
    assert observed == ["UNKNOWN", "RUNNING", terminal]
    assert stopped == [12345]
