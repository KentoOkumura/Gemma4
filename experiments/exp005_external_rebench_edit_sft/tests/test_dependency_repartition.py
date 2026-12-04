from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

EXPERIMENT = Path(__file__).resolve().parents[1]


def load(name, monkeypatch):
    monkeypatch.syspath_prepend(str(EXPERIMENT))
    spec = importlib.util.spec_from_file_location(
        "repartition_test_" + name, EXPERIMENT / f"{name}.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def fixture_plan(monkeypatch):
    migration = load("dependency_repartition", monkeypatch)
    tasks = [{"instance_id": str(i)} for i in range(40)]
    order = hashlib.sha256(json.dumps([str(i) for i in range(40)]).encode()).hexdigest()
    state = {
        "total_issues": 40,
        "legacy_processed_issues": 1,
        "ordered_task_ids_sha256": order,
        "repartition": {"id": "five", "target_workers": 5, "phase": "draining"},
        "workers": {},
    }
    value = {
        "experiment": {"notebooks": []},
        "external_data": {
            "dependency_kaggle_cpu_slots": 5,
            "dependency_preparation_source_sha256": "pinned-install",
            "dependency_dirs": [],
            "dependency_part_manifests": {},
        },
        "runtime": {"kaggle": {"dependencies": {"kernel_sources": []}}},
    }
    manifests, receipts = {}, {}
    for i, processed in enumerate([2, 4, 1, 3]):
        kind = f"deps_worker_{i + 1:03d}"
        specification = {"index": i, "count": 4, "total_issues": 40}
        kernel, sha = f"owner/saved-{i}", str(i) * 64
        state["workers"][kind] = {
            "partition": specification,
            "phase": "idle",
            "version": 3,
            "processed_issues": processed,
            "consumed_versions": [1, 3],
            "superseded_versions": [2],
            "last_saved_kernel": kernel,
            "last_manifest_sha256": sha,
        }
        manifests[kind] = (
            {
                "task_partition": {
                    **specification,
                    "start": i * 10,
                    "stop": (i + 1) * 10,
                    "ordered_task_ids_sha256": order,
                },
                "processed_issues": processed,
                "total_issues": 10,
                "execution_finished": False,
                "preparation_source_sha256": "pinned-install",
            },
            sha,
        )
        receipts[kind] = {"kernel": kernel, "manifest_sha256": sha}
        nominal = f"/kaggle/input/notebooks/{kernel}/artifacts/checkpoint"
        value["external_data"]["dependency_dirs"].append(nominal)
        value["external_data"]["dependency_part_manifests"][nominal] = sha
        value["runtime"]["kaggle"]["dependencies"]["kernel_sources"].append(kernel)
    return migration, tasks, value, state, manifests, receipts


def test_remaining_five_partitions_retain_all_progress_without_overlap(monkeypatch):
    migration, tasks, value, state, manifests, receipts = fixture_plan(monkeypatch)
    plan = migration.build_plan(value, state, manifests, receipts)
    preparation = load("prepare_external_dependencies", monkeypatch)
    parallel = load("parallel_dependencies", monkeypatch)
    next_state = plan["new_state"]
    assert next_state["inherited_processed_issues"] == 10
    assert parallel.state_summary(next_state)["processed_issues"] == 10
    assert plan["remaining_issues"] == 30
    assigned = []
    for worker in next_state["workers"].values():
        rows, proof = preparation.partition_tasks(tasks, worker["partition"])
        assigned.extend(int(row["instance_id"]) for row in rows)
        manifest = {
            "task_partition": proof,
            "total_issues": len(rows),
            "processed_issues": len(rows),
            "execution_finished": True,
        }
        assert (
            parallel.validate_partition_manifest(manifest, worker["partition"], 0)
            == state["ordered_task_ids_sha256"]
        )
        worker.update(phase="finished", processed_issues=len(rows))
    excluded = {0, 1, 10, 11, 12, 13, 20, 30, 31, 32}
    assert len(assigned) == len(set(assigned)) == 30
    assert set(assigned).isdisjoint(excluded)
    assert set(assigned) | excluded == set(range(40))
    assert parallel.state_summary(next_state)["finished"]
    assert parallel.state_summary(next_state)["processed_issues"] == 40
    assert next_state["workers"]["deps_worker_002"]["superseded_versions"] == [2]
    assert (
        plan["new_config"]["external_data"]["dependency_preparation_source_sha256"]
        == "pinned-install"
    )
    assert len(plan["new_config"]["runtime"]["kaggle"]["deps_worker_005"]["kernel_sources"]) == 4


@pytest.mark.parametrize(
    "change", ["running", "preserving", "unconsumed", "receipt", "order", "missing_input"]
)
def test_switch_refuses_unverified_or_active_sources(monkeypatch, change):
    migration, _, value, state, manifests, receipts = fixture_plan(monkeypatch)
    worker = state["workers"]["deps_worker_001"]
    if change in {"running", "preserving"}:
        worker["phase"] = change
    elif change == "unconsumed":
        worker["consumed_versions"] = [1]
    elif change == "receipt":
        receipts["deps_worker_001"]["manifest_sha256"] = "wrong"
    elif change == "order":
        state["ordered_task_ids_sha256"] = "z" * 64
    else:
        value["external_data"]["dependency_dirs"] = []
    with pytest.raises(ValueError):
        migration.build_plan(value, state, manifests, receipts)


def test_drain_keeps_running_jobs_and_does_not_start_saved_worker(monkeypatch):
    parallel = load("parallel_dependencies", monkeypatch)
    calls = []
    monkeypatch.setattr(parallel, "recover_or_start", lambda *args: pytest.fail("Premature push"))
    state = {
        "repartition": {"phase": "draining"},
        "workers": {"one": {"phase": "idle"}, "two": {"phase": "running"}},
    }
    parallel.dispatch_idle(state, SimpleNamespace(ensure=lambda kind, worker: calls.append(kind)))
    assert calls == ["two"]


def test_interrupted_config_state_commit_is_recovered_once(tmp_path, monkeypatch):
    migration, _, value, state, manifests, receipts = fixture_plan(monkeypatch)
    plan = migration.build_plan(value, state, manifests, receipts)
    path = tmp_path / "dependency_repartition_plan.json"
    path.write_text(json.dumps(plan))
    monkeypatch.setattr(migration.execution, "ARTIFACTS", tmp_path)
    configs = []
    monkeypatch.setattr(migration.execution, "write_config", lambda v: configs.append(v))
    original_save = migration.execution.save

    def fail_state(path, data):
        raise OSError("simulated crash after config write")

    monkeypatch.setattr(migration.execution, "save", fail_state)
    with pytest.raises(OSError):
        migration.recover_commit()
    monkeypatch.setattr(migration.execution, "save", original_save)
    migrated = migration.recover_commit()
    assert len(migrated["workers"]) == 5
    updated = copy.deepcopy(migrated)
    updated["workers"]["deps_worker_001"].update(phase="running", version=4)
    original_save(tmp_path / "dependency_parallel_state.json", updated)
    assert migration.recover_commit() is None
    assert json.loads((tmp_path / "dependency_parallel_state.json").read_text()) == updated


def test_five_slots_are_shared_by_compute_and_preservation(monkeypatch):
    parallel = load("parallel_dependencies", monkeypatch)
    monkeypatch.setattr(
        parallel.execution, "config", lambda: {"external_data": {"dependency_kaggle_cpu_slots": 5}}
    )
    state = {"workers": {str(i): {"phase": "running"} for i in range(4)}}
    state["workers"].update(copy={"phase": "preserving"}, next={"phase": "idle"})
    monkeypatch.setattr(parallel, "recover_or_start", lambda *args: pytest.fail("Sixth slot"))
    parallel.dispatch_idle(state, SimpleNamespace(ensure=lambda *args: None))
