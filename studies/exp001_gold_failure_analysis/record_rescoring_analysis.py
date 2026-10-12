"""Record verified rescoring and its limited implication for GPU regeneration."""

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp001_budget_fit_baseline"
analysis_path = EXP / "artifacts/rescoring_analysis_v1.json"
analysis = json.loads(analysis_path.read_text())
abnormal_path = EXP / "artifacts/rescoring_abnormal_exits_v1.json"
abnormal = json.loads(abnormal_path.read_text())
path = EXP / "metrics.json"
metrics = json.loads(path.read_text())
repair = metrics["evidence"]["evaluation_environment_repair"]
run = repair["runs"]["rescore_v1"]
if run["worker_status"] != "COMPLETE" or run["summary"] != analysis["summary"]:
    raise ValueError("Rescoring was not recorded or independently verified")
run["execution_verification"] = {
    "path": str(analysis_path.relative_to(EXP)),
    "sha256": hashlib.sha256(analysis_path.read_bytes()).hexdigest(),
    "verified_checkpoint_files": analysis["verified_checkpoint_files"],
    "original_patch_bytes_verified": analysis["original_patch_bytes_verified"],
    "passed_junit_verified": analysis["passed_junit_verified"],
    "workspace_imports_verified": analysis["workspace_imports_verified"],
    "missing_or_changed_files": analysis["missing_or_changed_files"],
}
run["abnormal_pytest_exits"] = {
    "path": str(abnormal_path.relative_to(EXP)),
    "sha256": hashlib.sha256(abnormal_path.read_bytes()).hexdigest(),
    "collection_error_ids": [r["instance_id"] for r in abnormal if r["test_exit_code"] == 2],
    "internal_error_ids": [r["instance_id"] for r in abnormal if r["test_exit_code"] == 3],
    "test_timeout_ids": [r["instance_id"] for r in abnormal if r["test_exit_code"] == 124],
    "all_test_processes_exited_successfully": False,
    "collection_and_internal_error_observation": (
        "Task implementation names are missing or patched code has "
        "syntax/name/signature/property errors; "
        "these differ from the original missing third-party dependencies."
    ),
    "timeout_cause_confirmed": False,
}
previous = repair["regeneration_assessment"]
repair.setdefault("regeneration_assessment_history", {}).setdefault("after_audit_v5", previous)
assessment = {
    "source_generation_kernel_version": 2,
    "reference_audit_kernel_version": 7,
    "rescoring_kernel_version": 1,
    "gpu_regeneration_required_now": False,
    "reason": "Saved patch evaluation and reference-environment validation are complete using CPU.",
    "generation_environment_effect_not_measured_by_rescoring": True,
    "confirmed_generation_dependency_failures": analysis[
        "confirmed_generation_dependency_failures"
    ],
    "fresh_generation_performance_measured": False,
    "when_regeneration_is_required": (
        "To measure fresh generation under the repaired environment "
        "or compare baseline and candidate "
        "generation using that same environment."
    ),
    "next_step": (
        "Review the saved-answer result and decide baseline adoption "
        "or a fresh-generation comparison."
    ),
}
assessment_path = EXP / "artifacts/regeneration_assessment_after_rescore_v1.json"
assessment_path.write_text(json.dumps(assessment, ensure_ascii=False, indent=2) + "\n")
repair["regeneration_assessment"] = {
    "path": str(assessment_path.relative_to(EXP)),
    "sha256": hashlib.sha256(assessment_path.read_bytes()).hexdigest(),
    **assessment,
}
repair["next_action"] = assessment["next_step"]
metrics["notes"] = (
    "Original generation v2 and representative score retained. "
    "CPU audit v7 and saved-patch rescore v1 verified; no GPU regeneration or submission. "
    "Baseline adoption and experiment completion undecided."
)
metrics["updated_at"] = datetime.now(UTC).isoformat()
path.write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n")
print(json.dumps({"status": metrics["status"], "assessment": assessment}, ensure_ascii=False))
