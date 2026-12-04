"""Retain exact submission identity without changing experiment adoption/status."""

import json
from pathlib import Path

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
identity = json.loads((EXP / "artifacts/submission_v1/submission_identity.json").read_text())
ref = identity["submission"]["ref"]
path = EXP / "metrics.json"
metrics = json.loads(path.read_text())
record = metrics["submissions"][ref]
record.update({
    "kernel": identity["kernel"],
    "kernel_version": identity["kernel_version"],
    "output_file": "submission.zip",
    "submission_sha256": identity["submission_sha256"],
    "description": identity["message"],
    "monitor_started_at": identity["observed_at"],
    "scoring_elapsed_minutes": None,
    "scoring_elapsed_basis": "first_ref_specific_status_observation_to_terminal_observation",
    "notebook_runtime_seconds": None,
    "cv_evaluation": "public_129_first_attempts_mixed_parser_conditions",
    "parser_guard_in_submission": False,
    "identity_evidence": "artifacts/submission_v1/submission_identity.json",
    "package_evidence": "evidence.submission_package_v1",
})
metrics["evidence"]["official_submission_v1"] = {
    "submission_ref": ref,
    "initial_observation": identity,
    "local_tests_passed": 137,
    "input_replacement_test": "actual Notebook cells; missing public input and two reordered unknown IDs; no model/packaging stubs",
    "local_smoke_passed": True,
    "kaggle_cpu_packaging_complete": True,
    "submitted_exactly_once": True,
    "user_authorization": "提出に進んでください",
    "unverified": ["official hidden scoring result", "official parser behavior"],
}
path.write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n")
print(f"Recorded submission identity {ref}; experiment status retained: {metrics['status']}")
