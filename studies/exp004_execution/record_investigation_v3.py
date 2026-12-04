"""Record verified stopped-run evidence without judging experiment adoption."""

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

from kaggle import api

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
ROOT = EXP / "artifacts/kaggle_inference_v3"
PREFIX = "artifacts/budget_control_local_edit/"
report = json.loads((EXP / "artifacts/investigation_v3.json").read_text())
replay = json.loads((EXP / "artifacts/validation_replay_v3.json").read_text())
assert report["sealed_files_verified"] == report["sealed_files_total"] == 669
assert report["missing_sealed_files"] == [] and report["controller_rule_issues"] == []
assert replay["rejected_calls_replayed"] == sum(report["pre_execution_script_errors"].values()) == 247
listing = json.loads((ROOT / "output_listing.json").read_text())
names = [name for name in listing["files"] if name.startswith(PREFIX)]
missing = [name for name in names if not (ROOT / name).is_file()]
assert not missing, missing
observed = datetime.now(UTC).isoformat()
status = api.kernels_status("kentookumura/exp004-budget-control-local-edit-inference")
status_value = str(status.status).removeprefix("KernelWorkerStatus.")
status_observed_at = datetime.now(UTC).isoformat()
assert status_value == "CANCEL_ACKNOWLEDGED", status_value
audit = {
    "observed_at": observed, "kernel_version": 3,
    "source_sha256_verified": True, "checkpoint_files_verified": report["sealed_files_verified"],
    "downloaded_variant_files": len(names), "missing_variant_files": missing,
    "files_sha256": {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in names},
}
(ROOT / "download_audit.json").write_text(json.dumps(audit, indent=2) + "\n")
metrics_path = EXP / "metrics.json"
metrics = json.loads(metrics_path.read_text())
run = metrics["evidence"]["execution_runs"]["inference_v3"]
run.update({
    "worker_status": status_value,
    "worker_status_observed_at": status_observed_at,
    "user_requested_stop": True, "execution_finished_normally": False,
    "stopped_run_audit_observed_at": observed,
    "completed_task_count": report["completed_trace_count"],
    "started_task_count": report["started_task_count"],
    "resolved_count": report["resolved_count"],
    "outcomes": report["outcomes"],
    "denominator": 129, "full_model_comparison_run": False,
    "started_without_result": report["started_without_result"],
    "pre_execution_script_errors": report["pre_execution_script_errors"],
    "script_requests": report["script_requests"],
    "official_budgeted_calls": report["official_budgeted_calls"],
    "internal_operations": report["official_budgeted_calls"],
    "controller_rule_issues": report["controller_rule_issues"],
    "download_audit": "artifacts/kaggle_inference_v3/download_audit.json",
    "investigation": "artifacts/investigation_v3.json",
    "official_validation_replay": "artifacts/validation_replay_v3.json",
    "raw_pre_parser_model_responses_available": False,
    "notebook_runtime_seconds": None,
})
run.pop("worker_status_time_precision", None)
repair = metrics["evidence"]["call_interface_repair"]
repair.update(
    investigation_report="docs/surveys/exp004-v3-skill-call-failures_20261020.md",
    official_validation_replay_count=247,
    failure_before_controller_confirmed=True,
    model_vs_parser_root_cause_confirmed=False,
    additional_model_run_started=False,
)
implementation = metrics["evidence"]["implementation"]
implementation["official_skill_sandbox_checked"] = True
implementation["official_skill_wrapper_reference"]["official_budget_executor_exercised"] = True
metrics_path.write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n")
print(json.dumps({"variant_files": len(names), "sealed_files_verified": 669,
                  "completed_tasks": report["completed_trace_count"], "source_changed": False}))
