from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

EXPERIMENT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("worker_inputs_test", EXPERIMENT / "worker_inputs.py")
inputs = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(inputs)


@pytest.fixture
def archived(tmp_path):
    partition = {"index": 1, "count": 5, "completed_ranges": [[0, 2]], "total_issues": 10}
    external = {
        "revision": "fixed-data",
        "dependency_preparation_source_sha256": "fixed-installer",
        "dependency_partitions": {"worker": partition},
        "dependency_dirs": [],
        "dependency_part_manifests": {},
    }
    kernels = ["owner/metadata"]
    for name, proof, processed, ids in (
        ("old-partition", {**partition, "count": 4}, 1, ["old"]),
        ("original-worker", partition, 2, ["a", "b"]),
        ("replacement-worker", partition, 3, ["c"]),
        ("other-worker", {**partition, "index": 2}, 1, ["other"]),
    ):
        kernel = "owner/" + name
        root = "/kaggle/input/notebooks/" + kernel + "/artifacts/checkpoint"
        manifest = {
            "revision": "fixed-data",
            "preparation_source_sha256": "fixed-installer",
            "source_manifest_sha256": "fixed-source",
            "task_partition": proof,
            "processed_issues": processed,
            "files": {f"dependency_receipts/{key}.json": "sha" for key in ids},
        }
        content = json.dumps(manifest).encode()
        sha = hashlib.sha256(content).hexdigest()
        (tmp_path / f"{name}-manifest.json").write_bytes(content)
        (tmp_path / f"{name}-preserved.json").write_text(
            json.dumps({"kernel": kernel, "manifest_sha256": sha})
        )
        external["dependency_dirs"].append(root)
        external["dependency_part_manifests"][root] = sha
        kernels.append(kernel)
    value = {
        "external_data": external,
        "runtime": {"kaggle": {"worker": {"kernel_sources": kernels}}},
    }
    return value, {"partition": partition, "processed_issues": 3}, tmp_path


def test_plan_keeps_every_incremental_part_across_worker_replacement(archived):
    value, worker, directory = archived
    original = copy.deepcopy(value)
    plan = inputs.build_worker_input_plan(value, "worker", worker, directory)
    assert plan["kernel_sources"] == [
        "owner/metadata",
        "owner/original-worker",
        "owner/replacement-worker",
    ]
    assert plan["verified_receipt_count"] == plan["processed_issues"] == 3
    assert value == original
    value["external_data"]["dependency_worker_input_plans"] = {"worker": plan}
    value["runtime"]["kaggle"]["worker"]["kernel_sources"] = plan["kernel_sources"]
    bundle = copy.deepcopy(value)
    inputs.apply_worker_input_plan(bundle, "worker")
    assert bundle["external_data"]["dependency_dirs"] == plan["dependency_dirs"]
    assert len(value["external_data"]["dependency_dirs"]) == 4


@pytest.mark.parametrize("damage", ["missing_part", "corrupt_manifest", "changed_progress"])
def test_saved_progress_cannot_be_silently_dropped(archived, damage):
    value, worker, directory = archived
    if damage == "missing_part":
        root = value["external_data"]["dependency_dirs"].pop(1)
        del value["external_data"]["dependency_part_manifests"][root]
    elif damage == "corrupt_manifest":
        with (directory / "original-worker-manifest.json").open("a") as stream:
            stream.write(" ")
    else:
        worker["processed_issues"] = 4
    with pytest.raises(ValueError):
        inputs.build_worker_input_plan(value, "worker", worker, directory)


def test_packaged_inputs_must_match_attached_kernels(archived):
    value, worker, directory = archived
    plan = inputs.build_worker_input_plan(value, "worker", worker, directory)
    value["external_data"]["dependency_worker_input_plans"] = {"worker": plan}
    with pytest.raises(ValueError, match="attached checkpoints"):
        inputs.apply_worker_input_plan(value, "worker")


def test_input_limit_includes_competition_datasets_and_models():
    metadata = {
        "kernel_sources": list(range(47)),
        "dataset_sources": ["data"],
        "model_sources": ["model"],
        "competition_sources": ["competition"],
    }
    assert inputs.check_input_limit(metadata, 50) == 50
    metadata["kernel_sources"].append(47)
    with pytest.raises(ValueError, match="51 > 50"):
        inputs.check_input_limit(metadata, 50)
