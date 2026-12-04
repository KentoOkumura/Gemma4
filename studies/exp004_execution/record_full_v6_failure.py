"""Record v8's verified partial execution and unresolved server failure."""

import json
from datetime import UTC, datetime
from pathlib import Path

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
ROOT = EXP / "artifacts/kaggle_inference_v8"
OUT = ROOT / "artifacts/full_generation_v6/budget_control_local_edit"
metrics_path = EXP / "metrics.json"
metrics = json.loads(metrics_path.read_text())
download = json.loads((ROOT / "download_audit.json").read_text())
summary = json.loads((OUT / "summary.json").read_text())
records = json.loads((OUT / "task_results.json").read_text())
compile_proof = json.loads((OUT / "official_compile.json").read_text())
probe = json.loads((EXP / "artifacts/v8_parser_probe.json").read_text())
assert download["kernel_version"] == 8 and download["source_sha256_verified"]
assert summary["states"] == {"finished": 2, "unattempted": 127}
assert compile_proof["passed"]
session = download["sessions"][0]
session_path = OUT / "sessions" / session
error = json.loads((session_path / "generation_error.json").read_text())
finished = [row for row in records if row["state"] == "finished"]
assert [row["instance_id"] for row in finished] == ["fastapi_15661", "fastapi_15588"]
vllm_log = (session_path / "vllm.log").read_text()
proof = {
    "observed_at": datetime.now(UTC).isoformat(),
    "worker_status": "ERROR", "failure_stage": "before_third_task_health_check",
    "error": error["error"], "summary": summary,
    "tasks_finished": 2, "tasks_unattempted": 127, "resolved_finished_tasks": 0,
    "official_compile_observed": True, "model_generation_started": True,
    "started_task_ids": [row["instance_id"] for row in finished],
    "task_outcomes": [{"instance_id": row["instance_id"], "outcome": row["outcome"],
                       "timing": row["timing"], "pre_execution_script_errors": row["control_evidence"]["pre_execution_script_errors"],
                       "official_budgeted_calls": row["control_evidence"]["official_budgeted_calls"],
                       "internal_operations": row["control_evidence"]["internal_operations"]} for row in finished],
    "download_audit": str((ROOT / "download_audit.json").relative_to(EXP)),
    "generation_error_file": str((session_path / "generation_error.json").relative_to(EXP)),
    "vllm_log": str((session_path / "vllm.log").relative_to(EXP)),
    "vllm_last_log_line": vllm_log.splitlines()[-1],
    "server_health_timeout_seconds": 2,
    "server_health_failure_detail_available": False,
    "raw_capture_enabled": False,
    "server_root_cause_confirmed": False,
    "parser_probe": "artifacts/v8_parser_probe.json",
    "synthetic_parser_non_termination_reproduced": any(not p["terminated"] for p in probe["probes"]),
    "parser_probe_is_v8_cause_proof": False,
    "notebook_runtime_seconds": None,
    "additional_control_generation": False,
    "resubmitted_after_failure": False,
}
metrics["status"] = "failed"
metrics["evidence"]["execution_runs"]["inference_v8_full_generation_v6"].update(proof)
metrics["evidence"]["full_generation_v6"] = {
    "summary": summary, "current_run": "inference_v8_full_generation_v6",
    "performance_interpretation_allowed": False,
    "reason": "127 unattempted tasks and an unresolved shared server failure",
}
metrics_path.write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n")
(EXP / "artifacts/v8_failure_readout.json").write_text(json.dumps(proof, ensure_ascii=False, indent=2) + "\n")
print(json.dumps({"worker_status": "ERROR", "finished": 2, "unattempted": 127, "server_root_cause_confirmed": False}))
