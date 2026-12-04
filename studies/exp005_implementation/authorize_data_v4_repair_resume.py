"""Validate immutable evidence and authorize the user's single data v4 continuation."""

import hashlib
import json
import re
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from kaggle.api.kaggle_api_extended import KaggleApi

import run_environment_repair as repair
from inspect_output_inventory import inspect

EXP, ART = repair.EXP, repair.execution.ARTIFACTS


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


with repair.execution.execution_lock(ART / "execution.lock"):
    target = ART / "data_v4_repair_resume_20261021.json"
    assert not target.exists(), "Single authorization already recorded; inspect before continuing"
    state = json.loads((ART / "teacher_preparation_state.json").read_text())
    previous = state["data"]
    assert previous["phase"] == "blocked" and previous["version"] == 3
    assert len(state["jobs"]) == 31 and all(j["phase"] == "verified" for j in state["jobs"].values())
    metrics = json.loads((EXP / "metrics.json").read_text())["evidence"]["execution"]
    pid = metrics["runner"]["process_id"]
    assert not Path(f"/proc/{pid}").exists(), "Recorded runner is still present"
    assert max(j["version"] for j in metrics["jobs"]["data"].values()) == 3
    connection_path = ART / "teacher_repair_connection_20261020.json"
    connection = json.loads(connection_path.read_text())
    for name, expected in connection["source_sha256"].items():
        assert sha(EXP / name) == expected, name
    for name, expected in connection["preserved_state_sha256"].items():
        assert sha(ART / name) == expected, name
    for name, expected in connection["local_proof_sha256"].items():
        assert sha(Path(name)) == expected, name
    tests = ART / "teacher_repair_connection_tests.log"
    match = re.search(r"^(\d+) passed in [\d.]+s", tests.read_text(), re.MULTILINE)
    assert match and int(match[1]) == 264 and "FAILED" not in tests.read_text()
    checks = ART / "teacher_repair_connection_check.log"
    validation = ART / "teacher_repair_connection_validate.log"
    assert "All checks passed!" in checks.read_text()
    assert "experiment validation passed (strict)" in validation.read_text()
    config = repair.execution.config()
    entries = config["external_data"]["verified_environment_repairs"]
    assert entries == connection["verified_environment_repairs"]
    kernel = previous["metadata"]["id"]
    remote = inspect({"kind": "data", "kernel": kernel, "version": 3})
    assert remote["latest_version"] == 3
    assert remote["version_status"]["status"] == "CANCEL_ACKNOWLEDGED"
    api = KaggleApi()
    api.authenticate()
    verified_inputs = []
    for entry in entries:
        current = repair.remote_state(api, entry["kernel"], entry["version"])
        assert current["latest_version"] == entry["version"] == 1
        assert current["status"]["status"] == "COMPLETE"
        output = ART / "data_v4_input_recheck" / entry["plan_key"]
        manifest, manifest_sha = repair.fetch_json(
            api, entry["kernel"], 1, "artifacts/environment_repair/input_manifest.json", output
        )
        proof, proof_sha = repair.fetch_json(
            api, entry["kernel"], 1, "artifacts/environment_repair/verification.json", output
        )
        assert manifest_sha == entry["manifest_sha256"] == proof["manifest_sha256"]
        assert proof["all_files_verified"] and proof["verified_files"] == len(manifest["files"])
        assert set(entry["task_ids"]) <= set(manifest["ready_tasks"])
        verified_inputs.append({
            **entry, "remote": current, "verification_sha256": proof_sha,
            "verified_files": proof["verified_files"],
        })
    evidence = {
        "authorized_at_jst": datetime.now(ZoneInfo("Asia/Tokyo")).isoformat(),
        "authorization": "User: 次に進んでください; 続きを実行してください (2026-10-21)",
        "kernel": kernel, "authorized_version": 4, "maximum_additional_pushes": 1,
        "previous_data_state": previous, "remote_before": remote,
        "verified_inputs": verified_inputs,
        "connection_evidence": str(connection_path), "connection_sha256": sha(connection_path),
        "source_sha256": connection["source_sha256"],
        "validation": {"passed_tests": int(match[1]), "logs_sha256": {
            str(p): sha(p) for p in (tests, checks, validation)
        }},
        "verified_consolidation_groups": len(state["jobs"]),
        "data_repush_performed": False, "recurring_monitor": "PAUSED",
    }
    repair.execution.save(target, evidence)
    state["data"] = {
        "phase": "pending", "authorized_retry_after_version": 3,
        "authorization_evidence": str(target),
    }
    state["phase"] = "data_retry_authorized"
    repair.execution.save(ART / "teacher_preparation_state.json", state)
    repair.execution.record({
        "execution.data_v4_repair_resume_20261021": {
            "evidence": str(target), "authorized_at_jst": evidence["authorized_at_jst"],
            "version": 4, "maximum_additional_pushes": 1,
            "validation": evidence["validation"], "recurring_monitor": "PAUSED",
        },
        "execution.teacher_preparation.data": state["data"],
        "execution.runner.state": "data_retry_authorized",
        "execution.stop_reason": None,
    })
    print(json.dumps({"authorized_version": 4, "remote_before": remote,
                      "verified_inputs": verified_inputs, "data_push_performed": False}, indent=2))
