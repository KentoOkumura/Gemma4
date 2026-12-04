"""Retain observed v7 call forms, operation outcomes, and public test findings."""

import json
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
ID = "requests_7505_call_repair_v1"
report = json.loads((EXP / "artifacts/call_repair_diagnostic_v1_analysis.json").read_text())
metrics_path = EXP / "metrics.json"
metrics = json.loads(metrics_path.read_text())
proof = metrics["evidence"]["diagnostics"][ID]
result = report["task_result"]
failed = [call for call in report["calls"] if call["pre_execution_errors"]]
calls = [call for call in report["calls"] if call["name"] == "run_skill_script"]
cli_steps = {item["trace_step"] for item in proof["cli_parse_errors"]}
edit_forms = Counter()
edit_calls = []
for call in calls:
    args = call["arguments"].get("args")
    if not isinstance(args, list) or len(args) % 2 or not all(isinstance(v, str) for v in args):
        continue
    options = dict(zip(args[::2], args[1::2], strict=True))
    if options.get("--op") == "edit":
        form = "search_replace_pair" if {"--search", "--replace"} <= options.keys() else "blocks" if "--blocks" in options else "other"
        edit_forms[form] += 1
        edit_calls.append({"trace_step_id": call["trace_step_id"], "form": form, "arguments": call["arguments"]})

root = EXP / "artifacts/kaggle_inference_v7/artifacts/diagnostics" / ID
junit = []
for path in root.glob("tasks/*/agent/attempt_001/junit/*.xml"):
    tree = ElementTree.parse(path)
    counts = Counter()
    failures = []
    for case in tree.findall(".//testcase"):
        outcome = "passed"
        for label in ("failure", "error", "skipped"):
            node = case.find(label)
            if node is not None:
                outcome = "xfailed" if label == "skipped" and node.attrib.get("type") == "pytest.xfail" else label
                if label != "skipped":
                    failures.append({"name": case.attrib.get("name"), "classname": case.attrib.get("classname"), "message": node.attrib.get("message"), "text": (node.text or "")[-1800:]})
                break
        counts[outcome] += 1
    junit.append({"path": str(path.relative_to(EXP)), "counts": dict(counts), "failures": failures})

fields = ("trace_step_id", "arguments", "parser_inputs", "pre_execution_errors")
finding = {
    "failed_calls": [{key: call[key] for key in fields} for call in failed],
    "cli_rejected_calls": [{key: call[key] for key in fields} for call in calls if call["trace_step_id"] in cli_steps],
    "script_path_counts": dict(Counter(str(c["arguments"].get("file_path")) for c in calls)),
    "edit_forms": dict(edit_forms), "edit_calls": edit_calls,
    "first_body_edit_operation": result["control_evidence"].get("first_body_edit_operation"),
    "body_changed_at_last_operation": result["control_evidence"].get("body_changed_at_last_operation"),
    "test_results": junit,
    "diagnostic_acceptance_passed": proof["acceptance_passed"],
    "full_generation_started": False,
}
proof["raw_failure_findings"] = finding
metrics_path.write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n")
print("Findings:", json.dumps(finding, ensure_ascii=False))
print("Operations:", json.dumps([{key: r.get(key) for key in ("operation", "op", "status", "error")} for r in result["control_evidence"]["responses"]], ensure_ascii=False))
print("Result:", json.dumps({key: value for key, value in result.items() if key not in ("control_evidence", "agent_patch", "test_output")}, ensure_ascii=False))
print("Patch:", result.get("agent_patch", ""))
print("Test summary:", result.get("test_output", "")[-700:])
