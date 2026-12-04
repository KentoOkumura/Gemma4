"""Inspect and retain the saved array-call diagnostic without new generation."""

import json
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
report = json.loads((EXP / "artifacts/array_call_diagnostic_v1_analysis.json").read_text())
metrics_path = EXP / "metrics.json"
metrics = json.loads(metrics_path.read_text())
proof = metrics["evidence"]["diagnostics"]["requests_7505_array_args_v1"]
result = report["task_result"]
failed = [c for c in report["calls"] if c["pre_execution_errors"]]
print("Failed calls:")
for call in failed:
    print(json.dumps({key: call[key] for key in ("trace_step_id", "arguments", "parser_inputs", "pre_execution_errors")}, ensure_ascii=False))
responses = result["control_evidence"]["responses"]
print("Operation responses:")
for response in responses:
    print(json.dumps({key: response.get(key) for key in ("operation", "op", "status", "error")}, ensure_ascii=False))
print("Result:", json.dumps({key: value for key, value in result.items() if key not in ("control_evidence", "agent_patch", "test_output")}, ensure_ascii=False))
print("Test summary:", result.get("test_output", "")[-700:])
print("Requests:", dict(Counter((r["engine_events"], r["response_events"], len(r["error_events"])) for r in report["requests"])))
print("Diagnostic:", json.dumps({key: proof.get(key) for key in ("notebook_runtime_seconds", "array_script_requests", "parser_replay_count", "http_trace_calls_matched", "acceptance_passed", "incomplete_requests", "incomplete_responses", "successful_edit_operations", "rejected_operations")}, ensure_ascii=False))
root = EXP / "artifacts/kaggle_inference_v6/artifacts/diagnostics/requests_7505_array_args_v1"
junit = []
for path in root.glob("tasks/*/agent/attempt_001/junit/*.xml"):
    tree = ElementTree.parse(path)
    cases = tree.findall(".//testcase")
    counts = Counter()
    failures = []
    for case in cases:
        outcome = "passed"
        for label in ("failure", "error", "skipped"):
            if case.find(label) is not None:
                outcome = label
                if label == "skipped" and case.find(label).attrib.get("type") == "pytest.xfail":
                    outcome = "xfailed"
                if label != "skipped":
                    node = case.find(label)
                    failures.append({"name": case.attrib.get("name"), "classname": case.attrib.get("classname"), "message": node.attrib.get("message"), "text": (node.text or "")[-1800:]})
                break
        counts[outcome] += 1
    junit.append({"path": str(path.relative_to(EXP)), "counts": dict(counts), "failures": failures})
print("JUnit:", json.dumps(junit, ensure_ascii=False))
proof["raw_failure_findings"] = {
    "failed_calls": [{key: call[key] for key in ("trace_step_id", "arguments", "parser_inputs", "pre_execution_errors")} for call in failed],
    "first_body_edit_operation": result["control_evidence"].get("first_body_edit_operation"),
    "body_changed_at_last_operation": result["control_evidence"].get("body_changed_at_last_operation"),
    "test_results": junit,
}
assert len(failed) == 2
assert all(call["arguments"].get("file_path") == "scripts/control.py`,skill_name:" for call in failed)
assert all('file_path:<|"|>scripts/control.py`' in "\n".join(call["parser_inputs"]) for call in failed)
assert proof["array_script_requests"] == report["script_requests"] == 29
cli_failed = [call for call in report["calls"] if call["trace_step_id"] == 20]
assert len(cli_failed) == 1
print("CLI rejected call:", json.dumps({key: cli_failed[0][key] for key in ("trace_step_id", "arguments", "parser_inputs")}, ensure_ascii=False))
proof["raw_failure_findings"].update(
    failure_shapes={"unclosed_file_path_string": 2, "required_outer_keys_inside_args": 0},
    cli_rejected_calls=[{key: call[key] for key in ("trace_step_id", "arguments", "parser_inputs")} for call in cli_failed],
    full_generation_ready=False,
)
metrics_path.write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n")
