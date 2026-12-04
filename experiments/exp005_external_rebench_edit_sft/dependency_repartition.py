"""Drain running Kaggle sessions, verify their saved outputs, then repartition once."""

from __future__ import annotations

import copy
import hashlib
import json
from datetime import UTC, datetime

import run_execution as execution
from prepare_external_dependencies import partition_indices


def begin_drain(state):
    request = execution.config()["external_data"].get("dependency_repartition_request")
    if not request or state.get("repartition", {}).get("id") == request["id"]:
        return
    if state.get("repartition"):
        raise ValueError("A dependency repartition already exists")
    limit = execution.config()["external_data"]["dependency_kaggle_cpu_slots"]
    if not len(state["workers"]) < request["target_workers"] <= limit:
        raise ValueError("Repartition target must increase workers within the CPU limit")
    state["repartition"] = {**request, "phase": "draining"}
    from parallel_dependencies import save_state

    save_state(state)
    execution.event("dependency_repartition_draining", **state["repartition"])


def build_plan(value, state, manifests, receipts):
    """Build the next allocation only from terminal, verified, consumed versions."""
    from parallel_dependencies import validate_partition_manifest

    request = state["repartition"]
    if request["phase"] != "draining":
        raise ValueError("Repartition was not requested")
    total = state["total_issues"]
    count = request["target_workers"]
    if count > value["external_data"]["dependency_kaggle_cpu_slots"]:
        raise ValueError("Repartition exceeds CPU slots")
    order = state["ordered_task_ids_sha256"]
    completed_ranges, old_coverage, proofs = [], [], {}
    for kind, worker in state["workers"].items():
        if worker["phase"] not in {"idle", "finished"}:
            raise ValueError("A previous worker has not finished preservation")
        if worker["version"] not in worker["consumed_versions"]:
            raise ValueError("A previous version has not been consumed")
        specification = worker["partition"]
        if specification.get("completed_ranges"):
            raise ValueError("Repeated range migrations require a new explicit implementation")
        positions, start, _, _ = partition_indices(total, specification)
        old_coverage.extend(positions)
        manifest, manifest_sha = manifests[kind]
        validate_partition_manifest(manifest, specification, -1, order)
        if (
            manifest["processed_issues"] != worker["processed_issues"]
            or manifest_sha != worker["last_manifest_sha256"]
            or manifest["preparation_source_sha256"]
            != value["external_data"]["dependency_preparation_source_sha256"]
        ):
            raise ValueError("Saved dependency progress or installation contract changed")
        receipt = receipts[kind]
        if receipt != {
            "kernel": worker["last_saved_kernel"],
            "manifest_sha256": manifest_sha,
        }:
            raise ValueError("Verified preservation receipt does not match the worker")
        nominal = f"/kaggle/input/notebooks/{receipt['kernel']}/artifacts/checkpoint"
        external = value["external_data"]
        if (
            nominal not in external["dependency_dirs"]
            or external["dependency_part_manifests"].get(nominal) != manifest_sha
            or receipt["kernel"] not in value["runtime"]["kaggle"]["dependencies"]["kernel_sources"]
        ):
            raise ValueError("Verified checkpoint is not attached to the next inputs")
        if worker["processed_issues"]:
            completed_ranges.append([start, start + worker["processed_issues"]])
        proofs[kind] = {
            "version": worker["version"],
            "processed_issues": worker["processed_issues"],
            **receipt,
        }
    if sorted(old_coverage) != list(range(total)):
        raise ValueError("Previous partitions have overlap or missing tasks")
    completed_ranges.sort()
    partitions = {
        f"deps_worker_{index + 1:03d}": {
            "index": index,
            "count": count,
            "total_issues": total,
            "completed_ranges": completed_ranges,
            "ordered_task_ids_sha256": order,
        }
        for index in range(count)
    }
    allocated = [
        position
        for specification in partitions.values()
        for position in partition_indices(total, specification)[0]
    ]
    completed = [position for start, stop in completed_ranges for position in range(start, stop)]
    if sorted(completed + allocated) != list(range(total)):
        raise ValueError("New partitions repeat or omit previously processed tasks")
    new_config = copy.deepcopy(value)
    external = new_config["external_data"]
    external["dependency_parallel_workers"] = count
    external["dependency_partitions"] = partitions
    external["dependency_repartition_request"] = {**request, "phase": "applied"}
    new_workers = {}
    for kind, specification in partitions.items():
        old = state["workers"].get(kind, {})
        settings = copy.deepcopy(new_config["runtime"]["kaggle"]["dependencies"])
        settings.pop("kernel_id", None)
        settings.update(include_experiment_sources=False, bootstrap_files=["config.yaml"])
        new_config["runtime"]["kaggle"][kind] = settings
        if kind not in new_config["experiment"]["notebooks"]:
            new_config["experiment"]["notebooks"].append(kind)
        new_workers[kind] = {
            "partition": specification,
            "phase": "idle",
            "processed_issues": 0,
            "consumed_versions": list(old.get("consumed_versions", [])),
            "superseded_versions": list(old.get("superseded_versions", [])),
        }
    new_state = {
        "total_issues": total,
        "legacy_processed_issues": state["legacy_processed_issues"],
        "inherited_processed_issues": len(completed),
        "ordered_task_ids_sha256": order,
        "workers": new_workers,
        "repartition": {**request, "phase": "applied", "saved_workers": proofs},
    }
    return {
        "id": request["id"],
        "phase": "prepared",
        "prepared_at": datetime.now(UTC).isoformat(),
        "previous_state": copy.deepcopy(state),
        "new_state": new_state,
        "new_config": new_config,
        "remaining_issues": len(allocated),
        "assignment_sizes": {
            kind: len(partition_indices(total, specification)[0])
            for kind, specification in partitions.items()
        },
    }


def recover_commit():
    """Finish a journaled config/state change before any job is dispatched."""
    path = execution.ARTIFACTS / "dependency_repartition_plan.json"
    if not path.exists():
        return None
    plan = json.loads(path.read_text())
    if plan["phase"] != "prepared":
        return None
    execution.write_config(plan["new_config"])
    execution.save(execution.ARTIFACTS / "dependency_parallel_state.json", plan["new_state"])
    plan["phase"] = "applied"
    plan["applied_at"] = datetime.now(UTC).isoformat()
    execution.save(path, plan)
    return plan["new_state"]


def activate_if_ready(state):
    if state.get("repartition", {}).get("phase") != "draining":
        return False
    if any(worker["phase"] not in {"idle", "finished"} for worker in state["workers"].values()):
        return False
    manifests, receipts = {}, {}
    for kind, worker in state["workers"].items():
        base = execution.ARTIFACTS / "kaggle_metadata" / f"{kind}-v{worker['version']}"
        content = base.with_name(base.name + "-manifest.json").read_bytes()
        manifests[kind] = (json.loads(content), hashlib.sha256(content).hexdigest())
        receipts[kind] = json.loads(base.with_name(base.name + "-preserved.json").read_text())
    plan = build_plan(execution.config(), state, manifests, receipts)
    execution.save(execution.ARTIFACTS / "dependency_repartition_plan.json", plan)
    updated = recover_commit()
    state.clear()
    state.update(updated)
    from parallel_dependencies import save_state

    save_state(state)
    execution.event(
        "dependency_repartition_applied",
        workers=len(state["workers"]),
        inherited_processed_issues=state["inherited_processed_issues"],
        remaining_issues=plan["remaining_issues"],
        assignment_sizes=plan["assignment_sizes"],
    )
    return True
