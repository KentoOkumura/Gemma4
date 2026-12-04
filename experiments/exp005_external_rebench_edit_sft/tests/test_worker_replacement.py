import importlib.util
from copy import deepcopy
from pathlib import Path

import pytest


def load(name, monkeypatch):
    experiment = Path(__file__).resolve().parents[1]
    monkeypatch.syspath_prepend(str(experiment))
    spec = importlib.util.spec_from_file_location(name, experiment / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def inputs():
    partitions = {
        f"deps_worker_{index + 1:03d}": {
            "index": index,
            "count": 5,
            "total_issues": 30,
            "completed_ranges": [[0, 5]],
        }
        for index in range(5)
    }
    config = {
        "experiment": {"notebooks": list(partitions)},
        "external_data": {"dependency_partitions": partitions},
        "runtime": {"kaggle": {kind: {"enable_gpu": False} for kind in partitions}},
    }
    state = {
        "total_issues": 30,
        "inherited_processed_issues": 5,
        "workers": {
            kind: {
                "partition": part,
                "phase": "failed" if kind == "deps_worker_002" else "running",
                "version": 4,
                "processed_issues": 0,
                "consumed_versions": [],
                "metadata": {"id": kind},
            }
            for kind, part in partitions.items()
        },
    }
    return config, state


def test_replace_only_failed_worker_keeps_other_jobs_and_task_assignment(monkeypatch):
    module = load("replace_dependency_worker", monkeypatch)
    config, state = inputs()
    state["workers"]["deps_worker_002"]["consumed_versions"] = [1, 3]
    state["repartition"] = {"saved_workers": {"deps_worker_002": {"version": 3}}}
    before = deepcopy((config, state))
    updated_config, updated_state = module.replacement_plan(
        config, state, "deps_worker_002", "deps_worker_006", 4
    )
    assert (config, state) == before
    assert len(updated_state["workers"]) == 5
    assert updated_state["inherited_processed_issues"] == 5
    for kind, row in state["workers"].items():
        if kind != "deps_worker_002":
            assert updated_state["workers"][kind] == row
    assert (
        updated_config["external_data"]["dependency_partitions"]["deps_worker_006"]
        == (config["external_data"]["dependency_partitions"]["deps_worker_002"])
    )
    assert updated_state["workers"]["deps_worker_006"]["phase"] == "idle"
    assert (
        updated_state["retired_workers"]["deps_worker_002:v4"]
        == state["workers"]["deps_worker_002"]
    )


@pytest.mark.parametrize("change", ["running", "saved", "version", "overlap", "used"])
def test_unsafe_replacement_is_rejected(monkeypatch, change):
    module = load("replace_dependency_worker", monkeypatch)
    config, state = inputs()
    worker = state["workers"]["deps_worker_002"]
    if change == "running":
        worker["phase"] = "running"
    elif change == "saved":
        worker["processed_issues"] = 2
    elif change == "version":
        worker["version"] = 5
    elif change == "overlap":
        worker["partition"]["index"] = 0
    else:
        config["runtime"]["kaggle"]["deps_worker_006"] = {}
    with pytest.raises(ValueError):
        module.replacement_plan(config, state, "deps_worker_002", "deps_worker_006", 4)
