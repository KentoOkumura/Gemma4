from __future__ import annotations

import ast
import copy
import hashlib
import importlib.util
import json
import sys
import time
from pathlib import Path

import pytest
import yaml

EXPERIMENT = Path(__file__).resolve().parents[1]


def load(name, monkeypatch):
    monkeypatch.syspath_prepend(str(EXPERIMENT))
    spec = importlib.util.spec_from_file_location("migration_" + name, EXPERIMENT / (name + ".py"))
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


def config():
    return copy.deepcopy(yaml.safe_load((EXPERIMENT / "config.yaml").read_text()))


def test_migrated_receipts_pin_the_preserved_worker_install_and_snapshot_functions():
    functions = []
    # Those receipts were produced by the pre-repair workers. Their source and
    # manifest pins must remain intact when the next installer is changed.
    text = (EXPERIMENT / f"{EXPERIMENT.name}_deps_worker_001.py").read_text()
    for name in ("prepare_one", "ensure_task_snapshot", "restore_snapshot"):
        node = next(node for node in ast.parse(text).body if getattr(node, "name", None) == name)
        functions.append(ast.get_source_segment(text, node))
    assert (
        hashlib.sha256("\n".join(functions).encode()).hexdigest()
        == config()["external_data"]["dependency_preparation_source_sha256"]
    )


def test_deadline_kills_the_running_install_command(monkeypatch):
    preparation = load("prepare_external_dependencies", monkeypatch)
    with pytest.raises(preparation.DependencyWindowExpired):
        preparation.dependency_run(
            time.monotonic() + 0.1,
            [sys.executable, "-c", "import time; time.sleep(30)"],
            check=True,
        )


def test_changed_snapshot_is_rejected_before_installation(tmp_path, monkeypatch):
    preparation = load("prepare_external_dependencies", monkeypatch)
    saved = tmp_path / "snapshots/task.tar.gz"
    saved.parent.mkdir()
    saved.write_bytes(b"changed source")
    with pytest.raises(preparation.SnapshotContentMismatch):
        preparation.ensure_task_snapshot(
            {
                "instance_id": "task",
                "snapshot_file": "snapshots/task.tar.gz",
                "snapshot_sha256": "0" * 64,
            },
            tmp_path / "output",
            [tmp_path],
            config(),
            None,
        )


def test_kaggle_metadata_parts_are_verified_before_joining(tmp_path, monkeypatch):
    import tarfile

    inputs = load("dependency_inputs", monkeypatch)
    settings = config()
    source = tmp_path / "expected.json"
    source.write_text("immutable metadata")
    archive = tmp_path / "metadata.tar.xz"
    with tarfile.open(archive, "w:xz") as stream:
        stream.add(source, arcname="expected.json")
    content = archive.read_bytes()
    parts = tmp_path / "kaggle/notebook/artifacts"
    parts.mkdir(parents=True)
    values = []
    for number, chunk in enumerate((content[:20], content[20:])):
        part = parts / f"part_{number}.bin"
        part.write_bytes(chunk)
        values.append({"name": part.name, "sha256": inputs.file_sha(part)})
    settings["external_data"]["dependency_bootstrap_dir"] = str(tmp_path / "bootstrap")
    settings["external_data"]["dependency_metadata_transport"] = {
        "input_root": str(tmp_path / "kaggle"),
        "parts": values,
        "archive_sha256": inputs.file_sha(archive),
    }
    inputs.assemble_dependency_metadata(settings)
    assert (tmp_path / "bootstrap/expected.json").read_bytes() == source.read_bytes()
    (parts / values[0]["name"]).write_bytes(b"changed")
    with pytest.raises(ValueError, match="Verified Kaggle metadata part missing"):
        inputs.assemble_dependency_metadata(settings)


def test_local_environment_failures_are_retried_after_moving_to_kaggle(tmp_path, monkeypatch):
    inputs = load("dependency_inputs", monkeypatch)
    settings = config()
    task = {"instance_id": "one", "install_config": {"install": ["apt-get update"]}}
    receipt = tmp_path / "dependency_receipts/one.json"
    receipt.parent.mkdir()
    receipt.write_text(
        json.dumps(
            {
                "instance_id": "one",
                "ready": False,
                "files": {},
                "preparation_contract_sha256": inputs.dependency_contract(task, settings),
            }
        )
    )
    (tmp_path / "input_manifest.json").write_text(
        json.dumps({"revision": settings["external_data"]["revision"]})
    )
    assert inputs.saved_dependency(task, [tmp_path], settings) is None


@pytest.mark.parametrize("compression", ["gz", "xz"])
def test_bootstrap_reconstructs_exact_metadata_and_rejects_changed_content(
    tmp_path, monkeypatch, compression
):
    import gzip
    import lzma

    import pyarrow as pa
    import pyarrow.parquet as pq

    inputs = load("dependency_inputs", monkeypatch)
    settings = config()
    bootstrap, output = tmp_path / "bootstrap", tmp_path / "source"
    bootstrap.mkdir()
    (output / "raw").mkdir(parents=True)
    settings["external_data"]["dependency_bootstrap_dir"] = str(bootstrap)
    settings["external_data"]["dependency_source_cache_dir"] = str(output)
    row = {"instance_id": "one", "language": "python", "patch": "immutable patch"}
    parquet = output / "raw/tasks.parquet"
    pq.write_table(
        pa.Table.from_pylist([row, dict(row, instance_id="two", language="java")]), parquet
    )
    extra = {"snapshot_sha256": "fixed source"}
    filename = "task_additions.json." + compression
    compressed_open = lzma.open if compression == "xz" else gzip.open
    with compressed_open(bootstrap / filename, "wt") as stream:
        json.dump({"one": extra}, stream)
    expected = {}
    for name, content in {
        "tasks.jsonl": json.dumps(dict(row, **extra)) + "\n",
        "ancestry.json": "{}",
        "public_tasks.jsonl": "",
    }.items():
        (bootstrap / name).write_text(content)
        expected[name] = inputs.file_sha(bootstrap / name)
    specification = {
        "revision": settings["external_data"]["revision"],
        "parquet_files": {"tasks.parquet": inputs.file_sha(parquet)},
        "columns": list(row),
        "additions_file": filename,
        "expected_files": expected,
    }
    spec = bootstrap / "source_specification.json"
    spec.write_text(json.dumps(specification))
    monkeypatch.setattr(
        inputs.urllib.request, "urlretrieve", lambda *args: pytest.fail("Network not expected")
    )
    result = inputs.rebuild_external_metadata(settings)
    assert (result / "tasks.jsonl").read_bytes() == (bootstrap / "tasks.jsonl").read_bytes()
    assert json.loads((result / "input_manifest.json").read_text())["files"] == expected
    specification["expected_files"]["tasks.jsonl"] = "0" * 64
    spec.write_text(json.dumps(specification))
    with pytest.raises(ValueError, match="Reconstructed task metadata differs"):
        inputs.rebuild_external_metadata(settings)


def test_resume_preserves_failures_and_leaves_deadline_interruption_pending(tmp_path, monkeypatch):
    preparation = load("prepare_external_dependencies", monkeypatch)
    settings = config()
    settings["external_data"]["dependency_preparation_source_sha256"] = settings["external_data"][
        "dependency_preparation_next_source_sha256"
    ]
    settings["external_data"]["dependency_python_cache_dir"] = str(tmp_path / "pythons")
    source = tmp_path / "source"
    source.mkdir()
    tasks = [
        {"instance_id": name, "install_config": {"install": ["original command"]}}
        for name in ("first", "second")
    ]
    for name, value in [
        ("input_manifest.json", {"revision": settings["external_data"]["revision"], "files": {}}),
        ("ancestry.json", {}),
    ]:
        (source / name).write_text(json.dumps(value))
    (source / "tasks.jsonl").write_text("".join(json.dumps(task) + "\n" for task in tasks))
    (source / "public_tasks.jsonl").write_text("")
    monkeypatch.setattr(preparation, "split_tasks", lambda *args: {"tasks": tasks})
    attempted = []

    def interrupted(task, *args):
        attempted.append(task["instance_id"])
        if task["instance_id"] == "first":
            raise ValueError("original task environment cannot be restored")
        raise preparation.DependencyWindowExpired("session ended")

    monkeypatch.setattr(preparation, "prepare_one", interrupted)
    partial = preparation.materialize(settings, tmp_path / "part1", source_inputs=source)
    assert partial["processed_issues"] == 1
    assert not partial["execution_finished"]
    assert not (tmp_path / "part1/dependency_receipts/second.json").exists()
    attempted.clear()

    def continued(task, *args):
        attempted.append(task["instance_id"])
        return {"instance_id": task["instance_id"], "ready": True, "files": {}}

    monkeypatch.setattr(preparation, "prepare_one", continued)
    complete = preparation.materialize(
        settings, tmp_path / "part2", source_inputs=source, resume_inputs=[tmp_path / "part1"]
    )
    assert complete["execution_finished"]
    assert complete["processed_issues"] == 2
    assert attempted == ["second"]
    results = json.loads((tmp_path / "part2/dependency_preparation.json").read_text())
    assert [row["ready"] for row in results] == [False, True]


def test_uploaded_directory_shards_recreate_the_source_view(tmp_path, monkeypatch):
    inputs = load("dependency_inputs", monkeypatch)
    settings = config()
    settings["external_data"]["input_dir"] = str(tmp_path / "seed")
    settings["external_data"]["dependency_source_cache_dir"] = str(tmp_path / "view")
    source = tmp_path / "seed/source_000/tasks.jsonl"
    source.parent.mkdir(parents=True)
    source.write_text("immutable tasks")
    index = {
        "revision": settings["external_data"]["revision"],
        "manifest": {"files": {}},
        "mapping": {"tasks.jsonl": "source_000/tasks.jsonl"},
    }
    (tmp_path / "seed/seed_index.json").write_text(json.dumps(index))
    assert (inputs.external_input_view(settings) / "tasks.jsonl").read_text() == "immutable tasks"
    assert (inputs.external_input_view(settings) / "tasks.jsonl").read_text() == "immutable tasks"
    index["mapping"] = {"../escaped": "source_000/tasks.jsonl"}
    (tmp_path / "seed/seed_index.json").write_text(json.dumps(index))
    with pytest.raises(ValueError, match="Unsafe"):
        inputs.external_input_view(settings)


def test_mounted_interpreters_are_copied_to_executable_runtime_storage(tmp_path, monkeypatch):
    inputs = load("dependency_inputs", monkeypatch)
    original = tmp_path / "dataset/python3"
    original.parent.mkdir()
    original.write_bytes(b"fixed interpreter")
    original.chmod(0o444)
    destination = tmp_path / "runtime/interpreters/3.12/bin/python3"
    inputs.place_dependency_input(original, destination, "interpreters/3.12/bin/python3")
    assert not destination.is_symlink()
    assert destination.read_bytes() == original.read_bytes()
    assert destination.stat().st_mode & 0o111


def test_controller_resumes_a_running_kaggle_job_without_another_push(tmp_path, monkeypatch):
    execution = load("run_execution", monkeypatch)
    monkeypatch.setattr(execution, "EXPERIMENT", tmp_path)
    monkeypatch.setattr(execution, "config", config)
    monkeypatch.setattr(execution, "event", lambda *args, **kwargs: None)
    job = {"version": 7, "metadata": {"id": "kentookumura/test"}}
    (tmp_path / "metrics.json").write_text(
        json.dumps({"evidence": {"execution": {"jobs": {"dependencies": {"7": job}}}}})
    )
    monkeypatch.setattr(execution, "make", lambda *args: pytest.fail("must not push again"))
    monkeypatch.setattr(execution, "finish_notebook", lambda *args: args)
    assert execution.run_notebook("dependencies") == ("dependencies", job["metadata"], 7)
    (tmp_path / "metrics.json").write_text(
        json.dumps(
            {
                "evidence": {
                    "execution": {
                        "dependency_preparation": {"consumed_versions": [7]},
                        "jobs": {"dependencies": {"1": {"version": 1}, "7": job}},
                    }
                }
            }
        )
    )

    def next_job(*args):
        raise RuntimeError("a new job must be prepared")

    monkeypatch.setattr(execution, "make", next_job)
    with pytest.raises(RuntimeError, match="new job"):
        execution.run_notebook("dependencies")
    state = json.loads((tmp_path / "metrics.json").read_text())
    state["evidence"]["execution"]["dependency_preparation"]["consumed_versions"] = []
    state["evidence"]["execution"]["jobs"]["dependencies"]["7"]["outcome"] = "failed"
    (tmp_path / "metrics.json").write_text(json.dumps(state))
    with pytest.raises(RuntimeError, match="new job"):
        execution.run_notebook("dependencies")


def test_large_cli_progress_does_not_prevent_failure_recording(tmp_path, monkeypatch, capsys):
    from types import SimpleNamespace

    execution = load("run_execution", monkeypatch)
    monkeypatch.setattr(execution, "EXPERIMENT", tmp_path)
    monkeypatch.setattr(execution, "ARTIFACTS", tmp_path)
    (tmp_path / "README.md").write_text("- 次: 実行中。\n")
    (tmp_path / "SESSION_NOTES.md").write_text("## 現在の作業\n\n実行中。\n\n## 次のアクション\n")
    stderr = "upload progress █\n" * 40000 + "Expecting value: line 1 column 1 (char 0)\n"
    monkeypatch.setattr(
        execution.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(returncode=1, stdout="", stderr=stderr),
    )
    monkeypatch.setattr(
        execution, "main", lambda: execution.command(["kaggle", "datasets", "create"])
    )
    recorded = []

    def record_make(*args):
        # Linux limits each argv string to 128 KiB, even below total ARG_MAX.
        assert all(len(arg.encode()) < 128 * 1024 for arg in args)
        recorded.append(args)

    monkeypatch.setattr(execution, "make", record_make)
    with pytest.raises(RuntimeError, match="Expecting value") as caught:
        execution.execute()
    assert len(str(caught.value).encode()) < 20000
    assert stderr in capsys.readouterr().out
    state = json.loads((tmp_path / "execution_state.json").read_text())
    assert state["stage"] == "execution_stopped"
    assert "Expecting value" in state["error"]
    assert len(recorded) == 2
    assert "STATUS=failed" in recorded[-1]
    assert 'execution.runner.state="stopped"' in recorded[-1][1]


def test_pending_dataset_receipt_avoids_reupload_when_status_is_temporarily_403(
    tmp_path, monkeypatch
):
    from types import SimpleNamespace

    kaggle_api = importlib.import_module("kaggle.api.kaggle_api_extended")

    execution = load("run_execution", monkeypatch)
    monkeypatch.setattr(execution, "ARTIFACTS", tmp_path / "artifacts")
    directory = tmp_path / "input"
    directory.mkdir()
    manifest = directory / "input_manifest.json"
    manifest.write_text('{"files": {}}')
    receipt = execution.ARTIFACTS / "kaggle_metadata/dataset-test.json"
    receipt.parent.mkdir(parents=True)
    receipt.write_text(
        json.dumps(
            {
                "manifest_sha256": hashlib.sha256(manifest.read_bytes()).hexdigest(),
                "state": "accepted",
            }
        )
    )
    monkeypatch.setattr(kaggle_api, "KaggleApi", lambda: SimpleNamespace(authenticate=lambda: None))
    responses = iter(
        [
            SimpleNamespace(returncode=1, stderr="403 Client Error: Forbidden", stdout=""),
            SimpleNamespace(returncode=0, stderr="", stdout='{"status":"ready"}'),
        ]
    )

    def status_only(*args, **kwargs):
        assert args[:3] == ("datasets", "status", "kentookumura/test")
        assert kwargs == {"check": False}
        return next(responses)

    monkeypatch.setattr(execution, "kaggle", status_only)
    monkeypatch.setattr(execution, "event", lambda *args, **kwargs: None)
    monkeypatch.setattr(execution.time, "sleep", lambda *args: None)
    assert execution.dataset(directory, "test") == "kentookumura/test"
    assert json.loads(receipt.read_text())["state"] == "ready"
