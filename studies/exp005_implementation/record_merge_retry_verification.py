"""Save a separate observation without changing the running controller's state or metrics."""

import json
import sys
from datetime import UTC, datetime
from pathlib import Path

experiment = Path(__file__).resolve().parents[2] / "experiments/exp005_external_rebench_edit_sft"
sys.path.insert(0, str(experiment))
import run_execution as execution
from consolidate_dependencies import verify_group

state = json.loads((execution.ARTIFACTS / "teacher_preparation_state.json").read_text())
metrics = json.loads((experiment / "metrics.json").read_text())
plan = execution.config()["external_data"]["dependency_consolidation"]
rows = []
for kind in ("deps_merge_001", "deps_merge_002"):
    job = state["jobs"][kind]
    assert job["version"] == 2 and job["phase"] == "verified"
    history = metrics["evidence"]["execution"]["jobs"][kind]
    assert sorted(history) == ["1", "2"]
    assert history["2"]["outcome"] == "complete"
    group = next(item for item in plan["groups"] if item["kind"] == kind)
    output = Path(job["output"]) / "artifacts/checkpoint"
    manifest_sha = verify_group(plan, group, output)
    assert manifest_sha == job["manifest_sha256"]
    proof = json.loads((output / "verification.json").read_text())
    rows.append({"kind": kind, "version": 2, "started_at": history["2"]["at"],
                 "kernel": job["metadata"]["id"], "outcome": "complete",
                 "manifest_sha256": manifest_sha, "verification": proof})
observation = {
    "at": datetime.now(UTC).isoformat(),
    "authorization": "User explicitly approved each repaired v2 once",
    "jobs": rows,
    "verified_groups_at_observation": sum(job["phase"] == "verified" for job in state["jobs"].values()),
    "total_groups": len(state["jobs"]),
    "data": state["data"],
    "controller": metrics["evidence"]["execution"]["runner"],
    "recurring_monitor": "PAUSED",
}
destination = execution.ARTIFACTS / "consolidation_cell_repair/retry_v2_verified.json"
execution.save(destination, observation)
print(json.dumps(observation, indent=2))
