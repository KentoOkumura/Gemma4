"""Record the human-authorized single data v3 retry after verifying its inputs."""

import hashlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

from inspect_output_inventory import inspect

EXP = Path(__file__).resolve().parents[2] / "experiments/exp005_external_rebench_edit_sft"
sys.path.insert(0, str(EXP))
import run_execution as execution


with execution.execution_lock(execution.ARTIFACTS / "execution.lock"):
    output = execution.ARTIFACTS / "data_v3_retry_20261020.json"
    if output.exists():
        raise RuntimeError("This single retry authorization has already been recorded")
    state_path = execution.ARTIFACTS / "teacher_preparation_state.json"
    state = json.loads(state_path.read_text())
    assert state["data"]["phase"] == "failed" and state["data"]["version"] == 2
    assert len(state["jobs"]) == 31
    assert all(job["phase"] == "verified" for job in state["jobs"].values())
    metrics = json.loads((EXP / "metrics.json").read_text())
    active = metrics["evidence"]["execution"]
    assert not Path(f"/proc/{active['runner']['process_id']}").exists()
    history = active["jobs"]["data"]
    assert max(row["version"] for row in history.values()) == 2
    assert history["1"]["outcome"] == history["2"]["outcome"] == "failed"
    repair = json.loads(
        (execution.ARTIFACTS / "data_v2_failure_repair_20261020.json").read_text()
    )
    for name, expected in repair["repair"]["source_sha256"].items():
        assert hashlib.sha256((EXP / name).read_bytes()).hexdigest() == expected, name
    preserved = json.loads(
        (execution.ARTIFACTS / "official_wheel_preservation_verified_20261020.json").read_text()
    )
    assert preserved["manifest_sha256"] == repair["repair"]["manifest_sha256"]
    assert preserved["verification"]["all_files_verified"] is True
    assert preserved["verification"]["verified_files"] == 41
    kernel = repair["data"]["kernel"]
    remote = inspect({"kind": "data", "kernel": kernel, "version": 2})
    assert remote["latest_version"] == 2, remote
    assert remote["version_status"]["status"] == "ERROR", remote
    evidence = {
        "authorized_at": datetime.now(UTC).isoformat(),
        "authorization": "User explicitly requested 再実行してください for repaired data v3",
        "authorized_kernel": kernel,
        "authorized_version": 3,
        "max_additional_pushes": 1,
        "previous_data_state": state["data"],
        "remote_before": remote,
        "repair_evidence": "artifacts/data_v2_failure_repair_20261020.json",
        "source_sha256": repair["repair"]["source_sha256"],
        "preserved_manifest_sha256": preserved["manifest_sha256"],
        "consolidation_plan_sha256": state["plan_sha256"],
        "consolidation_jobs": state["jobs"],
        "data_repush_performed": False,
        "recurring_monitor": "PAUSED",
    }
    execution.save(output, evidence)
    state["data"] = {
        "phase": "pending",
        "authorized_retry_after_version": 2,
        "authorization_evidence": str(output),
    }
    state["phase"] = "data_retry_authorized"
    execution.save(state_path, state)
    execution.record({
        "execution.data_v3_retry_20261020": {
            "evidence": str(output),
            "authorized_at": evidence["authorized_at"],
            "authorized_version": 3,
            "max_additional_pushes": 1,
            "recurring_monitor": "PAUSED",
        },
        "execution.teacher_preparation.data": state["data"],
        "execution.runner.state": "data_retry_authorized",
        "execution.stop_reason": None,
    })
    print(json.dumps({
        "evidence": str(output),
        "remote_before": remote["version_status"]["status"],
        "authorized_version": 3,
        "source_sha256_verified": True,
        "push_performed": False,
    }, indent=2))
