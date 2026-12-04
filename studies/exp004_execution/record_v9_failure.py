"""Record the v9 stop after verifying downloaded outcomes and exact parser replay."""

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
ROOT = EXP / "artifacts/kaggle_inference_v9"
OUT = ROOT / "artifacts/full_generation_v6/budget_control_local_edit"
RUN = "inference_v9_full_generation_v6_resume"
metrics_path = EXP / "metrics.json"
metrics = json.loads(metrics_path.read_text())
audit = json.loads((ROOT / "download_failure_audit.json").read_text())
readout = json.loads((EXP / "artifacts/v9_failure_readout.json").read_text())
manifest = json.loads((OUT / "manifest.json").read_text())
summary = json.loads((OUT / "summary.json").read_text())
records = json.loads((OUT / "task_results.json").read_text())
old_root = EXP / "artifacts/kaggle_inference_v8/artifacts/full_generation_v6/budget_control_local_edit"
old = {r["instance_id"]: r for r in json.loads((old_root / "task_results.json").read_text())}
retained = ["fastapi_15661", "fastapi_15588"]
assert manifest["resume_history"][0]["previous_manifest_sha256"] == hashlib.sha256((old_root / "manifest.json").read_bytes()).hexdigest()
assert all(row == old[row["instance_id"]] for row in records if row["instance_id"] in retained)
assert summary["states"] == {"finished": 17, "unattempted": 112}
assert summary["resolved"] == 5 and readout["exact_input_nonadvancing_loop_reproduced"]
assert json.loads((OUT / "official_compile.json").read_text())["passed"]
session = OUT / "sessions" / audit["session"]
next_task = next(row["instance_id"] for row in records if row["state"] == "unattempted")
proof = {
    "observed_at": datetime.now(UTC).isoformat(),
    "worker_status": "ERROR", "execution_finished": True,
    "failure_stage": "health_check_before_task_18", "next_unattempted_task": next_task,
    "error": json.loads((session / "generation_error.json").read_text())["error"],
    "summary": summary, "tasks_finished": 17, "tasks_unattempted": 112,
    "new_tasks_finished": 15, "resolved_finished_tasks": 5,
    "retained_task_rows_identical": True, "previous_manifest_sha256_verified": True,
    "official_compile_observed": True, "capture_installed_observed": True,
    "server_health_failure": readout["health_failure"],
    "server_process_alive_at_health_failure": readout["server_process_returncode"] is None,
    "server_root_cause_confirmed": True,
    "server_root_cause": "Pinned official _parse_gemma4_array non-advancing loop on actual malformed Gemma output",
    "last_parser_input_time": readout["last_parser_input"]["recorded_at"],
    "last_parser_request_id": readout["last_parser_input"]["request_id"],
    "exact_saved_input_reproduced_locally": True,
    "raw_capture_sha256_verified": True,
    "raw_capture_files_verified": audit["raw_files_sha256_verified"],
    "failure_readout": "artifacts/v9_failure_readout.json",
    "download_audit": str((ROOT / "download_failure_audit.json").relative_to(EXP)),
    "server_stack": str((session / "raw_calls/server-stack-197.log").relative_to(EXP)),
    "server_failure_file": str((session / "server_failure.json").relative_to(EXP)),
    "all_task_evidence_files_downloaded": False,
    "notebook_runtime_seconds": None,
    "resubmitted_after_failure": False,
}
metrics["status"] = "failed"
metrics["evidence"]["execution_runs"][RUN].update(proof)
metrics["evidence"]["full_generation_v6"] = {
    "summary": summary, "summary_source_run": RUN, "current_run": RUN,
    "performance_interpretation_allowed": False,
    "reason": "112 unattempted tasks; official parser non-advancing loop confirmed from saved input and server stack",
}
metrics_path.write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n")
print(json.dumps({key: proof[key] for key in ("worker_status", "tasks_finished", "tasks_unattempted", "resolved_finished_tasks", "next_unattempted_task", "server_root_cause_confirmed")}, ensure_ascii=False))
