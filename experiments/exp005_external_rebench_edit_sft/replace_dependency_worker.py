"""Plan a fresh notebook identity without changing the assigned task partition."""

from copy import deepcopy

from prepare_external_dependencies import partition_indices


def replacement_plan(config, state, old_kind, new_kind, expected_version):
    worker = state["workers"][old_kind]
    if worker["version"] != expected_version or worker["phase"] != "failed":
        raise ValueError("Only the specified failed version can be replaced")
    inherited_version = (
        state.get("repartition", {}).get("saved_workers", {}).get(old_kind, {}).get("version", 0)
    )
    if worker["processed_issues"] or any(
        version > inherited_version for version in worker["consumed_versions"]
    ):
        raise ValueError("This replacement requires no saved progress in the new partition")
    if new_kind in config["runtime"]["kaggle"] or new_kind in state["workers"]:
        raise ValueError("Replacement identity is already used")
    partitions = config["external_data"]["dependency_partitions"]
    if partitions != {kind: row["partition"] for kind, row in state["workers"].items()}:
        raise ValueError("Configuration and saved partition state disagree")
    total = state["total_issues"]
    assigned = []
    for specification in partitions.values():
        assigned.extend(partition_indices(total, specification)[0])
    excluded = {
        position
        for start, stop in worker["partition"].get("completed_ranges", [])
        for position in range(start, stop)
    }
    if len(assigned) != len(set(assigned)) or excluded.intersection(assigned):
        raise ValueError("Assigned tasks overlap")
    if excluded.union(assigned) != set(range(total)):
        raise ValueError("Task coverage has gaps")
    if len(excluded) != state.get("inherited_processed_issues", 0):
        raise ValueError("Inherited progress does not match excluded tasks")

    value, updated = deepcopy(config), deepcopy(state)
    value["runtime"]["kaggle"][new_kind] = deepcopy(value["runtime"]["kaggle"][old_kind])
    value["experiment"]["notebooks"].append(new_kind)
    value["external_data"]["dependency_partitions"] = {
        new_kind if kind == old_kind else kind: specification
        for kind, specification in partitions.items()
    }
    replacement = {
        "partition": deepcopy(worker["partition"]),
        "phase": "idle",
        "processed_issues": 0,
        "consumed_versions": [],
        "superseded_versions": [],
    }
    updated["workers"] = {
        new_kind if kind == old_kind else kind: replacement if kind == old_kind else row
        for kind, row in updated["workers"].items()
    }
    updated.setdefault("retired_workers", {})[f"{old_kind}:v{expected_version}"] = deepcopy(worker)
    return value, updated
