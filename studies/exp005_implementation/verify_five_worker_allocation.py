"""Audit the saved five-worker allocation and immutable checkpoint references."""

import hashlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import yaml

experiment = Path(__file__).resolve().parents[2] / "experiments/exp005_external_rebench_edit_sft"
sys.path.insert(0, str(experiment))
from prepare_external_dependencies import partition_indices  # noqa: E402

artifacts = experiment / "artifacts"
plan = json.loads((artifacts / "dependency_repartition_plan.json").read_text())
state = json.loads((artifacts / "dependency_parallel_state.json").read_text())
config = yaml.safe_load((experiment / "config.yaml").read_text())
assert plan["phase"] == state["repartition"]["phase"] == "applied"
assert len(state["workers"]) == 5
total = state["total_issues"]
completed = []
saved = {}
for kind, worker in plan["previous_state"]["workers"].items():
    spec = worker["partition"]
    start = total * spec["index"] // spec["count"]
    completed.extend(range(start, start + worker["processed_issues"]))
    base = artifacts / "kaggle_metadata" / f"{kind}-v{worker['version']}"
    content = base.with_name(base.name + "-manifest.json").read_bytes()
    digest = hashlib.sha256(content).hexdigest()
    manifest = json.loads(content)
    receipt = json.loads(base.with_name(base.name + "-preserved.json").read_text())
    assert manifest["processed_issues"] == worker["processed_issues"]
    assert digest == receipt["manifest_sha256"] == worker["last_manifest_sha256"]
    assert receipt["kernel"] == worker["last_saved_kernel"]
    assert manifest["task_partition"]["ordered_task_ids_sha256"] == state["ordered_task_ids_sha256"]
    saved[kind] = {"version": worker["version"], **receipt}

expected_remaining = sorted(set(range(total)) - set(completed))
assigned = []
sizes = {}
for index, (kind, worker) in enumerate(sorted(state["workers"].items())):
    assert worker["partition"] == config["external_data"]["dependency_partitions"][kind]
    positions, _, _, remaining = partition_indices(total, worker["partition"])
    expected = expected_remaining[
        len(expected_remaining) * index // 5 : len(expected_remaining) * (index + 1) // 5
    ]
    assert positions == expected
    assert remaining == len(expected_remaining)
    assert all(row["kernel"] in worker["metadata"]["kernel_sources"] for row in saved.values())
    assigned.extend(positions)
    sizes[kind] = len(positions)
assert len(completed) == len(set(completed)) == state["inherited_processed_issues"]
assert len(assigned) == len(set(assigned)) == plan["remaining_issues"]
assert set(completed).isdisjoint(assigned)
assert sorted(completed + assigned) == list(range(total))
assert sizes == plan["assignment_sizes"]
report = {
    "checked_at_utc": datetime.now(UTC).isoformat(),
    "plan_applied_at": plan["applied_at"],
    "total_issues": total,
    "inherited_processed_issues": len(completed),
    "remaining_issues": len(assigned),
    "assignment_sizes": sizes,
    "duplicate_or_missing_indices": 0,
    "processed_indices_reassigned": 0,
    "ordered_task_ids_sha256": state["ordered_task_ids_sha256"],
    "saved_checkpoints_verified": saved,
    "new_versions": {kind: row["version"] for kind, row in state["workers"].items()},
}
path = artifacts / "five_worker_allocation_audit.json"
path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
print(json.dumps(report, ensure_ascii=False, indent=2))
