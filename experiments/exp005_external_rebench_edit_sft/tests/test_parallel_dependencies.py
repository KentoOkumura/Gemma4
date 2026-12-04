from __future__ import annotations

import copy
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

EXPERIMENT = Path(__file__).resolve().parents[1]


def load(name, monkeypatch):
    monkeypatch.syspath_prepend(str(EXPERIMENT))
    spec = importlib.util.spec_from_file_location(
        "parallel_test_" + name, EXPERIMENT / (name + ".py")
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_explicitly_superseded_failed_version_is_not_reused(tmp_path, monkeypatch):
    parallel = load("parallel_dependencies", monkeypatch)
    monkeypatch.setattr(parallel.execution, "EXPERIMENT", tmp_path)
    jobs = {"2": {"version": 2, "outcome": "failed"}}
    (tmp_path / "metrics.json").write_text(
        json.dumps({"evidence": {"execution": {"jobs": {"worker": jobs}}}})
    )
    worker = {"consumed_versions": [1, 3]}
    with pytest.raises(RuntimeError, match="Repair failed"):
        parallel.recover_or_start("worker", worker)
    monkeypatch.setattr(parallel.execution, "start_notebook", lambda kind: ({"id": kind}, 4))
    worker["superseded_versions"] = [2]
    assert parallel.recover_or_start("worker", worker) == ({"id": "worker"}, 4)


def test_partitions_preserve_global_selection_and_have_no_overlap(monkeypatch):
    preparation = load("prepare_external_dependencies", monkeypatch)
    tasks = [
        {"instance_id": str(index), "split": "confirm" if index % 5 else "train"}
        for index in range(5219)
    ]
    all_parts, proofs = [], []
    for index in range(4):
        rows, proof = preparation.partition_tasks(
            tasks, {"index": index, "count": 4, "total_issues": 5219}
        )
        all_parts.extend(rows)
        proofs.append(proof)
    assert all_parts == tasks
    assert len({row["instance_id"] for row in all_parts}) == len(tasks)
    assert len({proof["ordered_task_ids_sha256"] for proof in proofs}) == 1
    with pytest.raises(ValueError, match="fixed task selection"):
        preparation.partition_tasks(tasks[:-1], {"index": 0, "count": 4, "total_issues": 5219})


def test_different_population_and_false_completion_are_rejected(monkeypatch):
    parallel = load("parallel_dependencies", monkeypatch)
    specification = {"index": 1, "count": 4, "total_issues": 8}
    manifest = {
        "task_partition": {
            **specification,
            "start": 2,
            "stop": 4,
            "ordered_task_ids_sha256": "a" * 64,
        },
        "total_issues": 2,
        "processed_issues": 1,
        "execution_finished": False,
    }
    assert parallel.validate_partition_manifest(manifest, specification, 0) == "a" * 64
    with pytest.raises(ValueError, match="different ordered tasks"):
        parallel.validate_partition_manifest(manifest, specification, 0, "b" * 64)
    manifest["execution_finished"] = True
    with pytest.raises(ValueError, match="incomplete partition"):
        parallel.validate_partition_manifest(manifest, specification, 0)


@pytest.mark.parametrize("initial_remote", ["COMPLETE", "RUNNING", "UNKNOWN"])
def test_four_jobs_start_before_outputs_are_consumed_and_all_parts_are_required(
    tmp_path, monkeypatch, initial_remote
):
    parallel = load("parallel_dependencies", monkeypatch)
    execution = parallel.execution
    partitions = {
        f"deps_worker_{index + 1:03d}": {"index": index, "count": 4, "total_issues": 8}
        for index in range(4)
    }
    settings = {
        "external_data": {
            "dependency_parallel_workers": 4,
            "dependency_partitions": partitions,
            "dependency_kaggle_cpu_slots": 5,
        },
        "runtime": {"kaggle_log_status_interval_seconds": 0},
    }
    metrics = {
        "evidence": {
            "execution": {"dependency_preparation": {"processed_issues": 1, "finished": False}}
        }
    }
    (tmp_path / "metrics.json").write_text(json.dumps(metrics))
    monkeypatch.setattr(execution, "ARTIFACTS", tmp_path)
    monkeypatch.setattr(execution, "EXPERIMENT", tmp_path)
    monkeypatch.setattr(execution, "config", lambda: settings)
    monkeypatch.setattr(execution, "record", lambda *args, **kwargs: None)
    observed = []

    def start(kind, worker):
        observed.append(("start", kind))
        return {"id": kind}, 1

    def consume(kind, worker, state, **kwargs):
        assert len([item for item in observed if item[0] == "start"]) == 4
        assert not parallel.state_summary(state)["finished"]
        observed.append(("consume", kind))
        worker.update(phase="finished", processed_issues=2)
        parallel.save_state(state)

    monkeypatch.setattr(parallel, "recover_or_start", start)
    monkeypatch.setattr(parallel, "consume_part", consume)
    monkeypatch.setattr(
        parallel,
        "checkpoint_job",
        lambda kind, worker: {
            "kind": kind + "_copy",
            "metadata": {"id": kind + "_copy"},
            "version": 1,
        },
    )
    polls = []

    def remote_state(kernel):
        polls.append(kernel)
        return initial_remote if len(polls) <= 4 else "COMPLETE"

    for kind in partitions:
        (tmp_path / (kind + ".log")).write_text('{"dependency_execution_finished": false}')
    monkeypatch.setattr(execution, "kaggle_kernel_state", remote_state)
    monkeypatch.setattr(
        parallel,
        "LogReaders",
        lambda: SimpleNamespace(
            ensure=lambda *args: None,
            stop=lambda *args: None,
            close=lambda: None,
            path=lambda kind, worker: tmp_path / (kind + ".log"),
        ),
    )
    parallel.run_parallel_dependencies()
    state = json.loads((tmp_path / "dependency_parallel_state.json").read_text())
    assert parallel.state_summary(state)["finished"]
    assert parallel.state_summary(state)["processed_issues"] == 8
    assert [event for event, _ in observed] == ["start"] * 4 + ["consume"] * 4
    assert len(polls) == (8 if initial_remote == "COMPLETE" else 12)


@pytest.mark.parametrize("waiting_status", ["RUNNING", "UNKNOWN"])
def test_waiting_copy_does_not_block_verified_copy_or_duplicate_push(monkeypatch, waiting_status):
    parallel = load("parallel_dependencies", monkeypatch)
    state = {
        "workers": {
            "deps_worker_001": {"phase": "preserving", "version": 1},
            "deps_worker_003": {"phase": "preserving", "version": 1},
        }
    }
    jobs = {
        kind: {"kind": kind + "_copy", "metadata": {"id": kind + "_copy"}, "version": 2}
        for kind in state["workers"]
    }
    observed = []
    monkeypatch.setattr(parallel, "checkpoint_job", lambda kind, worker: jobs[kind])
    monkeypatch.setattr(
        parallel.execution, "config", lambda: {"external_data": {"dependency_kaggle_cpu_slots": 5}}
    )
    monkeypatch.setattr(
        parallel.execution,
        "kaggle_kernel_state",
        lambda kernel: waiting_status if kernel == "deps_worker_001_copy" else "COMPLETE",
    )

    def consume(kind, worker, state, *, checkpoint):
        assert checkpoint is jobs[kind]
        observed.append(("verified", kind))
        worker["phase"] = "idle"

    def dispatch(state, readers):
        for kind, worker in state["workers"].items():
            if worker["phase"] == "idle":
                assert ("verified", kind) in observed
                observed.append(("resume", kind))
                worker["phase"] = "running"

    monkeypatch.setattr(parallel, "consume_part", consume)
    monkeypatch.setattr(parallel, "dispatch_idle", dispatch)
    monkeypatch.setattr(parallel, "start_checkpoint", lambda *args: pytest.fail("Duplicate push"))
    readers = SimpleNamespace(ensure=lambda *args: None, stop=lambda *args: None)
    parallel.advance_checkpoints(state, readers)
    assert observed == [("verified", "deps_worker_003"), ("resume", "deps_worker_003")]
    assert state["workers"]["deps_worker_001"]["phase"] == "preserving"


def test_copies_use_free_slots_without_exceeding_total_cpu_limit(monkeypatch):
    parallel = load("parallel_dependencies", monkeypatch)
    state = {
        "workers": {
            "one": {"phase": "running"},
            "two": {"phase": "preserving"},
            "three": {"phase": "preserving"},
            "four": {"phase": "preserving"},
        }
    }
    existing = {"kind": "copy_two", "metadata": {"id": "copy_two"}, "version": 1}
    monkeypatch.setattr(
        parallel, "checkpoint_job", lambda kind, worker: existing if kind == "two" else None
    )
    monkeypatch.setattr(parallel.execution, "kaggle_kernel_state", lambda kernel: "UNKNOWN")
    monkeypatch.setattr(
        parallel.execution, "config", lambda: {"external_data": {"dependency_kaggle_cpu_slots": 3}}
    )
    started = []

    def start(kind, worker, state):
        started.append(kind)
        return {"kind": "copy_" + kind, "metadata": {"id": kind}, "version": 1}

    monkeypatch.setattr(parallel, "start_checkpoint", start)
    parallel.advance_checkpoints(state, SimpleNamespace(ensure=lambda *args: None))
    assert started == ["three"]


@pytest.mark.parametrize("remote", ["ERROR", "CANCELED", "CANCELLED"])
def test_failed_copy_is_recorded_without_restarting_it(monkeypatch, remote):
    parallel = load("parallel_dependencies", monkeypatch)
    job = {"kind": "copy_one", "metadata": {"id": "copy_one"}, "version": 2}
    monkeypatch.setattr(parallel, "checkpoint_job", lambda *args: job)
    monkeypatch.setattr(parallel.execution, "kaggle_kernel_state", lambda kernel: remote)
    evidence = []
    monkeypatch.setattr(parallel.execution, "record", evidence.append)
    monkeypatch.setattr(
        parallel, "start_checkpoint", lambda *args: pytest.fail("Repeated failed push")
    )
    monkeypatch.setattr(parallel, "save_state", lambda state: None)
    monkeypatch.setattr(
        parallel.execution, "config", lambda: {"external_data": {"dependency_kaggle_cpu_slots": 5}}
    )
    worker = {"phase": "preserving", "version": 11, "processed_issues": 423}
    parallel.advance_checkpoints(
        {"workers": {"one": worker}}, SimpleNamespace(stop=lambda *args: None)
    )
    assert evidence[0]["execution.jobs.copy_one.2.outcome"] == "failed"
    assert worker["phase"] == "preservation_blocked"
    assert worker["processed_issues"] == 423
    assert worker["version"] == 11
    assert worker["checkpoint_block"]["version"] == 2
    assert worker["checkpoint_block"]["automatic_retry"] is False


def test_blocked_preservation_survives_restart_and_other_workers_continue(tmp_path, monkeypatch):
    parallel = load("parallel_dependencies", monkeypatch)
    execution = parallel.execution
    partitions = {"blocked": {"index": 0}, "healthy": {"index": 1}}
    blocked = {
        "partition": partitions["blocked"],
        "phase": "preservation_blocked",
        "version": 11,
        "processed_issues": 423,
        "consumed_versions": [9],
        "metadata": {"id": "owner/blocked"},
        "checkpoint_block": {"kind": "copy_blocked", "version": 2, "automatic_retry": False},
    }
    state = {
        "total_issues": 1000,
        "legacy_processed_issues": 0,
        "workers": {
            "blocked": blocked,
            "healthy": {
                "partition": partitions["healthy"],
                "phase": "preserving",
                "version": 1,
                "processed_issues": 400,
                "metadata": {"id": "owner/healthy"},
            },
        },
    }
    (tmp_path / "dependency_parallel_state.json").write_text(json.dumps(state))
    monkeypatch.setattr(execution, "ARTIFACTS", tmp_path)
    monkeypatch.setattr(execution, "record", lambda *args: None)
    monkeypatch.setattr(
        execution,
        "config",
        lambda: {
            "external_data": {
                "dependency_partitions": partitions,
                "dependency_kaggle_cpu_slots": 5,
            },
            "runtime": {"kaggle_log_status_interval_seconds": 0},
        },
    )
    monkeypatch.setattr(
        parallel,
        "LogReaders",
        lambda: SimpleNamespace(
            stop=lambda *args: None,
            close=lambda: None,
            ensure=lambda *args: None,
        ),
    )
    job = {"kind": "copy_healthy", "version": 1, "metadata": {"id": "owner/copy_healthy"}}

    def checkpoint(kind, worker):
        assert kind == "healthy"
        return job

    def consume(kind, worker, current, **kwargs):
        assert kind == "healthy"
        worker.update(phase="idle", processed_issues=450)

    started = []

    def start(kind, worker):
        started.append(kind)
        return {"id": "owner/healthy"}, 2

    class EndObservation(Exception):
        pass

    def stop_observing(seconds):
        raise EndObservation

    monkeypatch.setattr(parallel, "checkpoint_job", checkpoint)
    monkeypatch.setattr(parallel, "consume_part", consume)
    monkeypatch.setattr(parallel, "recover_or_start", start)
    monkeypatch.setattr(execution, "kaggle_kernel_state", lambda kernel: "COMPLETE")
    monkeypatch.setattr(parallel.time, "sleep", stop_observing)
    with pytest.raises(EndObservation):
        parallel.run_parallel_dependencies()
    after = json.loads((tmp_path / "dependency_parallel_state.json").read_text())
    assert after["workers"]["blocked"] == blocked
    assert started == ["healthy"]
    assert after["workers"]["healthy"]["version"] == 2
    assert not parallel.state_summary(after)["finished"]


@pytest.mark.parametrize("recovers", [True, False])
def test_metadata_connection_timeouts_have_bounded_retries(tmp_path, monkeypatch, recovers):
    execution = load("run_execution", monkeypatch)
    metadata = {"id": "owner/worker", "is_private": True}
    receipt = tmp_path / "kaggle_metadata/worker-v1"
    receipt.mkdir(parents=True)
    calls = []

    def pull(*args):
        calls.append(args)
        if not recovers or len(calls) == 1:
            raise RuntimeError("Kaggle pull failed: ConnectTimeoutError")
        (receipt / "kernel-metadata.json").write_text(json.dumps(metadata))

    monkeypatch.setattr(execution, "ARTIFACTS", tmp_path)
    monkeypatch.setattr(execution, "kaggle", pull)
    monkeypatch.setattr(
        execution,
        "config",
        lambda: {
            "runtime": {
                "kaggle_metadata_verify_attempts": 3,
                "kaggle_metadata_verify_retry_seconds": 0,
            }
        },
    )
    if recovers:
        execution.verify_remote_metadata("worker", metadata, 1)
        assert len(calls) == 2
    else:
        with pytest.raises(RuntimeError, match="ConnectTimeoutError"):
            execution.verify_remote_metadata("worker", metadata, 1)
        assert len(calls) == 3


def test_source_publication_waits_for_terminal_success(tmp_path, monkeypatch):
    execution = load("run_execution", monkeypatch)
    states = iter(["RUNNING", "UNKNOWN", "COMPLETE"])
    waits = []
    monkeypatch.setattr(execution, "ARTIFACTS", tmp_path)
    monkeypatch.setattr(execution, "config", lambda: {"runtime": {"kaggle_log_retry_seconds": 30}})
    monkeypatch.setattr(execution, "kaggle_kernel_state", lambda kernel: next(states))
    monkeypatch.setattr(execution.time, "sleep", waits.append)
    execution.wait_for_source_publication("owner/source")
    assert waits == [30, 30]
    monkeypatch.setattr(execution, "kaggle_kernel_state", lambda kernel: "ERROR")
    with pytest.raises(RuntimeError, match="cannot be attached"):
        execution.wait_for_source_publication("owner/source")


@pytest.mark.parametrize("corrected", [True, False])
def test_missing_input_metadata_is_retried_but_never_accepted(tmp_path, monkeypatch, corrected):
    execution = load("run_execution", monkeypatch)
    expected = {
        "id": "owner/copy",
        "is_private": True,
        "enable_gpu": False,
        "enable_tpu": False,
        "enable_internet": False,
        "kernel_sources": ["owner/source"],
    }
    receipt = tmp_path / "kaggle_metadata/copy-v1"
    receipt.mkdir(parents=True)
    calls = []

    def pull(*args):
        calls.append(args)
        remote = {
            **expected,
            "kernel_sources": expected["kernel_sources"] if corrected and len(calls) > 1 else [],
        }
        (receipt / "kernel-metadata.json").write_text(json.dumps(remote))

    monkeypatch.setattr(execution, "ARTIFACTS", tmp_path)
    monkeypatch.setattr(
        execution,
        "config",
        lambda: {
            "runtime": {
                "kaggle_metadata_verify_attempts": 3,
                "kaggle_metadata_verify_retry_seconds": 0,
            }
        },
    )
    monkeypatch.setattr(execution, "kaggle", pull)
    if corrected:
        execution.verify_remote_metadata("copy", expected, 1)
        assert len(calls) == 2
    else:
        with pytest.raises(RuntimeError, match="kernel_sources"):
            execution.verify_remote_metadata("copy", expected, 1)
        assert len(calls) == 3


def test_restart_recovers_existing_push_without_duplicating_it(tmp_path, monkeypatch):
    parallel = load("parallel_dependencies", monkeypatch)
    job = {"metadata": {"id": "owner/worker"}, "version": 2}
    (tmp_path / "metrics.json").write_text(
        json.dumps({"evidence": {"execution": {"jobs": {"deps_worker_001": {"2": job}}}}})
    )
    monkeypatch.setattr(parallel.execution, "EXPERIMENT", tmp_path)
    monkeypatch.setattr(parallel.execution, "verify_remote_metadata", lambda *args: None)
    monkeypatch.setattr(
        parallel.execution, "start_notebook", lambda *args: pytest.fail("Duplicate push")
    )
    assert parallel.recover_or_start("deps_worker_001", {"consumed_versions": [1]}) == (
        job["metadata"],
        2,
    )


def test_partition_materialization_reuses_legacy_receipts(tmp_path, monkeypatch):
    preparation = load("prepare_external_dependencies", monkeypatch)
    settings = yaml.safe_load((EXPERIMENT / "config.yaml").read_text())
    settings["external_data"]["dependency_preparation_source_sha256"] = settings["external_data"][
        "dependency_preparation_next_source_sha256"
    ]
    settings["external_data"]["dependency_partition"] = {"index": 1, "count": 2, "total_issues": 4}
    for name in (
        "dependency_python_cache_dir",
        "dependency_git_cache_dir",
        "dependency_command_cache_dir",
    ):
        settings["external_data"][name] = str(tmp_path / name)
    settings["external_data"]["dependency_start_min_free_bytes"] = 0
    source = tmp_path / "source"
    source.mkdir()
    (source / "input_manifest.json").write_text(
        json.dumps({"revision": settings["external_data"]["revision"], "files": {}})
    )
    (source / "ancestry.json").write_text("{}")
    (source / "public_tasks.jsonl").write_text("")
    tasks = [{"instance_id": str(index), "install_config": {}} for index in range(4)]
    (source / "tasks.jsonl").write_text("\n".join(map(json.dumps, tasks)))
    monkeypatch.setattr(preparation, "split_tasks", lambda *args: {"tasks": tasks})
    monkeypatch.setattr(
        preparation,
        "saved_dependency",
        lambda task, *args: (
            {"instance_id": "2", "ready": False} if task["instance_id"] == "2" else None
        ),
    )
    attempted = []

    def prepare(task, *args):
        attempted.append(task["instance_id"])
        return {"instance_id": task["instance_id"], "ready": True, "files": {}}

    monkeypatch.setattr(preparation, "prepare_one", prepare)
    manifest = preparation.materialize(settings, tmp_path / "output", source_inputs=source)
    assert attempted == ["3"]
    assert manifest["processed_issues"] == manifest["total_issues"] == 2
    assert manifest["task_partition"]["start"] == 2
    assert manifest["execution_finished"]


def test_checkpoint_names_do_not_collide_between_workers(tmp_path, monkeypatch):
    checkpoints = load("kaggle_checkpoints", monkeypatch)
    settings = copy.deepcopy(yaml.safe_load((EXPERIMENT / "config.yaml").read_text()))
    observed = []
    for index in (1, 2):
        kind = f"deps_saved_w{index}_001"
        observed.append(
            checkpoints.configure_checkpoint_notebook(
                tmp_path, settings, f"owner/worker-{index}", 1, "a" * 64, kind=kind
            )
        )
    assert len(set(observed)) == 2
    assert settings["runtime"]["kaggle"][observed[0]]["kernel_sources"] == ["owner/worker-1"]
    assert settings["runtime"]["kaggle"][observed[1]]["kernel_sources"] == ["owner/worker-2"]
