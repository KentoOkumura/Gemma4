"""Summarize actionable failures in the verified partial comparison."""

import json
from collections import Counter
from pathlib import Path

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
comparison = json.loads((EXP / "artifacts/partial_comparison_v2.json").read_text())
root = EXP / "artifacts/kaggle_inference_v2/artifacts/budget_control_local_edit"
errors = Counter()
rejections = Counter()
invalid_examples = []
for path in root.glob("tasks/*/agent/attempt_001/traces/trace_*.json"):
    trace = json.loads(path.read_text())
    for step in trace.get("steps", []):
        observation = step.get("observation", {})
        content = observation.get("content") if isinstance(observation, dict) else None
        try:
            decoded = json.loads(content) if isinstance(content, str) else content
        except ValueError:
            continue
        if isinstance(decoded, dict) and decoded.get("error_code"):
            message = decoded.get("error", "")
            errors[str(message)] += 1
            if decoded["error_code"] == "INVALID_ARGUMENTS" and len(invalid_examples) < 3:
                invalid_examples.append({"trace": str(path.relative_to(root)),
                                         "error": message, "calls": step.get("tool_calls")})
for path in root.glob("tasks/*/agent/attempt_001/control_evidence.json"):
    for event in json.loads(path.read_text())["responses"]:
        if event.get("status") == "rejected":
            rejections[event.get("error", "")] += 1
rows = json.loads((root / "task_results.json").read_text())
finished = [r for r in rows if r["state"] == "finished"]
report = {
    "candidate_outcomes": dict(Counter(r["outcome"] for r in finished)),
    "controller_check_failures": [r for r in comparison["corrected_control_readout"]
                                  if not r["controller_checks_passed"]],
    "execution_error_tasks": [
        {"instance_id": r["instance_id"], "error_message": r.get("error_message")}
        for r in finished if r["outcome"] == "environment_or_execution_error"
    ],
    "script_errors": dict(errors), "controller_rejections": dict(rejections),
    "invalid_argument_examples": invalid_examples,
    "candidate_no_body_edit": sum(r["control_evidence"]["first_body_edit_operation"] is None for r in finished),
    "candidate_body_changed_at_last_operation": sum(r["control_evidence"]["body_changed_at_last_operation"] is True for r in finished),
    "candidate_official_budgeted_calls_total": sum(r["tool_calls"] for r in finished),
    "candidate_controller_operations_total": sum(r["control_evidence"]["internal_operations"] for r in finished),
    "candidate_all_tool_requests_total": sum(r["control_evidence"]["all_tool_requests"] for r in finished),
    "candidate_script_requests_total": sum(r["control_evidence"]["script_requests"] for r in finished),
    "candidate_generation_pipeline_seconds_total": sum(r["timing"]["generation_pipeline_seconds"] for r in finished),
}
(EXP / "artifacts/diagnostic_readout_v2.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
print(json.dumps(report, ensure_ascii=False, indent=2))
