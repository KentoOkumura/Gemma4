"""Record exact-version startup evidence for the single repaired data continuation."""

import hashlib
import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import run_environment_repair as repair
from inspect_output_inventory import inspect

EXP, ART = repair.EXP, repair.execution.ARTIFACTS


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


with repair.execution.execution_lock(ART / "execution.lock"):
    state = json.loads((ART / "teacher_preparation_state.json").read_text())
    job = state["data"]
    assert job["version"] == 4 and job["phase"] == "running"
    assert state["phase"] == "teacher_notebook_started"
    assert len(state["jobs"]) == 31 and all(j["phase"] == "verified" for j in state["jobs"].values())
    authorization = json.loads((ART / "data_v4_repair_resume_20261021.json").read_text())
    metrics = json.loads((EXP / "metrics.json").read_text())["evidence"]["execution"]
    assert metrics["runner"]["state"] == "teacher_started_controller_finished"
    assert not Path(f"/proc/{metrics['runner']['process_id']}").exists()
    history = metrics["jobs"]["data"]
    assert sorted(j["version"] for j in history.values() if j["version"] > 3) == [4]
    metadata = job["metadata"]
    assert metadata["is_private"] and not metadata["enable_gpu"]
    assert not metadata["enable_tpu"] and not metadata["enable_internet"]
    connection = json.loads((ART / "teacher_repair_connection_20261020.json").read_text())
    for name, expected in connection["source_sha256"].items():
        assert sha(EXP / name) == expected, name
    for name, expected in connection["preserved_state_sha256"].items():
        if name != "teacher_preparation_state.json":
            assert sha(ART / name) == expected, name
    for entry in connection["verified_environment_repairs"]:
        assert entry["kernel"] in metadata["kernel_sources"]
    remote = inspect({"kind": "data", "kernel": metadata["id"], "version": 4})
    assert remote["matches_latest_version"]
    local = json.loads((ART / "data_v4_local_process_observation.json").read_text())
    assert not local["process_alive"] and not local["locks"]
    log_path = ART / "kaggle_data_v4.log"
    text = log_path.read_text(errors="replace")
    target = ART / "data_v4_repair_resume_observation_20261021.json"
    previous_observation = json.loads(target.read_text()) if target.exists() else None
    at = datetime.now(ZoneInfo("Asia/Tokyo")).isoformat()
    report = {
        "observed_at_jst": at,
        "started_at_jst": datetime.fromisoformat(history["4"]["at"]).astimezone(
            ZoneInfo("Asia/Tokyo")
        ).isoformat(),
        "remote": remote, "metadata": metadata,
        "total_input_sources": sum(len(metadata[k]) for k in (
            "dataset_sources", "competition_sources", "kernel_sources", "model_sources"
        )),
        "data_pushes_after_version_3": 1,
        "authorization_evidence": str(ART / "data_v4_repair_resume_20261021.json"),
        "authorization_sha256": sha(ART / "data_v4_repair_resume_20261021.json"),
        "repair_connection": str(ART / "teacher_repair_connection_20261020.json"),
        "validation": authorization["validation"],
        "local_controller": local,
        "version_log": {"path": str(log_path), "sha256": sha(log_path),
                        "bytes": log_path.stat().st_size, "tail": text.splitlines()[-12:]},
        "log_version_provenance": {
            "method": "Canonical kernel live log; latest version checked before and after capture",
            "remote_before_capture": previous_observation["remote"] if previous_observation else None,
            "remote_after_capture": remote,
            "version_url_error_log": str(ART / "kaggle_data_v4_versioned_log_endpoint_error.log"),
        },
        "recurring_monitor": "PAUSED",
        "teacher_generation_completion_confirmed": False,
        "task_progress_confirmed": False,
        "training_started": False,
        "interpretation": "Exact-version startup observation only; RUNNING does not prove task progress.",
    }
    repair.execution.save(target, report)
    repair.execution.record({
        "execution.data_v4_repair_resume_20261021.observation": str(target),
        "execution.data_v4_repair_resume_20261021.started_at_jst": report["started_at_jst"],
        "execution.data_v4_repair_resume_20261021.data_pushes_after_version_3": 1,
        "execution.teacher_preparation.phase": state["phase"],
    })
    print(json.dumps({"started_at_jst": report["started_at_jst"], "remote": remote,
                      "version_log": report["version_log"],
                      "total_input_sources": report["total_input_sources"]}, ensure_ascii=False, indent=2))
