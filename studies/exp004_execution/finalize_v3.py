"""Record verified local repair evidence, preserving executed revision history."""

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
path = EXP / "metrics.json"
metrics = json.loads(path.read_text())
implementation = metrics["evidence"]["implementation"]
implementation.update(revision="v3", tests_passed=54, test_exp_passed=True,
                      check_exp_passed=True, official_compile_checked=False,
                      official_skill_sandbox_checked=False, full_model_comparison_run=False)
implementation["source_sha256"] = {
    name: hashlib.sha256((EXP / name).read_bytes()).hexdigest()
    for name in implementation["source_sha256"]
}
implementation["agent_packages"] = json.loads((EXP / "artifacts/packages/manifests.json").read_text())
assert implementation["agent_packages"]["budget_fit"]["submission_sha256"] == (
    metrics["evidence"]["implementation_history"]["v2"]["agent_packages"]["budget_fit"]["submission_sha256"]
)
implementation["parent_zip_byte_identical"] = True
implementation["zip_validation"]["budget_control_local_edit"] = {"passed": True, "validation_scope": "static"}
implementation["official_skill_wrapper_reference"].update(
    materialization_smoke_passed=True, official_budget_executor_exercised=False,
    structured_request_smoke_passed=True, legacy_json_request_smoke_passed=True,
)
implementation["verified_at"] = datetime.now(UTC).isoformat()
metrics["evidence"]["call_interface_repair"].update(
    local_tests_passed=54, pinned_gemma4_argument_parser_checked=True,
    multiline_edit_and_unicode_preserved=True, code_expressions_rejected=True,
    submit_budget_diagnostic_corrected=True, pre_execution_error_diagnostic_corrected=True,
    candidate_zip_static_validation_passed=True,
    candidate_submission_sha256=implementation["agent_packages"]["budget_control_local_edit"]["submission_sha256"],
    model_generation_started=False, official_compile_checked=False,
)
path.write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n")
print("Recorded v3 local validation and kept v2 execution history.")
