"""Summarize only evidence needed to assess the authorized interface repair."""

import json
from pathlib import Path

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
path = EXP / "metrics.json"
metrics = json.loads(path.read_text())
proof = metrics["evidence"]["diagnostics"]["requests_7505_call_repair_v1"]
analysis = json.loads((EXP / "artifacts/call_repair_diagnostic_v1_analysis.json").read_text())
old = json.loads((EXP / "artifacts/array_call_diagnostic_v1_analysis.json").read_text())
steps = {item["trace_step"] for item in proof["operation_argument_errors"]}
calls = [call for call in analysis["calls"] if call["name"] == "run_skill_script"]
rejected = [
    {key: call[key] for key in ("trace_step_id", "arguments", "parser_inputs")}
    for call in calls if call["trace_step_id"] in steps
]
finding = proof["raw_failure_findings"]
finding.update(
    operation_argument_rejected_calls=rejected,
    native_calls_starting_with_args=sum(
        any("call:run_skill_script{args:" in raw for raw in call["parser_inputs"])
        for call in calls
    ),
    patch_identical_to_version6=analysis["task_result"]["agent_patch"] == old["task_result"]["agent_patch"],
)
path.write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n")
summary = {key: proof.get(key) for key in (
    "notebook_runtime_seconds", "capture_records", "model_requests", "script_requests",
    "array_script_requests", "pre_execution_errors", "cli_parse_errors", "parser_replay_count",
    "http_trace_calls_matched", "incomplete_requests", "unchanged_manifest_fields",
    "modified_agent_files", "acceptance_passed",
)}
summary.update({key: finding[key] for key in ("operation_argument_rejected_calls", "native_calls_starting_with_args", "patch_identical_to_version6")})
(EXP / "artifacts/call_repair_review.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
print(json.dumps(summary, ensure_ascii=False, indent=2))
