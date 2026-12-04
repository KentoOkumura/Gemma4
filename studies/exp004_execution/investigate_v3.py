"""Audit the stopped v3 trace files and locate failures along the skill call path."""

import hashlib
import json
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
ROOT = EXP / "artifacts/kaggle_inference_v3/artifacts/budget_control_local_edit"
sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
manifest = json.loads((ROOT / "manifest.json").read_text())
metrics = json.loads((EXP / "metrics.json").read_text())
assert manifest["contract"]["source_sha256"] == metrics["evidence"]["execution_runs"]["inference_v3"]["source_sha256"]
seal = json.loads((ROOT / "checkpoint_sha256.json").read_text())
missing = []
for name, expected in seal.items():
    path = ROOT / name
    if not path.exists():
        missing.append(name)
    else:
        assert sha(path) == expected, name


def unpack(value):
    if isinstance(value, str):
        try:
            return unpack(json.loads(value))
        except (ValueError, TypeError):
            return value
    if isinstance(value, dict):
        return {key: unpack(item) for key, item in value.items()}
    if isinstance(value, list):
        return [unpack(item) for item in value]
    return value


def dicts(value):
    if isinstance(value, dict):
        yield value
        for item in value.values():
            yield from dicts(item)
    elif isinstance(value, list):
        for item in value:
            yield from dicts(item)


rows = []
controller_rule_issues = []
errors, messages, shapes, rejected, execution_forms = (Counter() for _ in range(5))
error_examples = []
controller_examples = []
repeated_failed_calls = 0
trace_files = sorted(ROOT.glob("tasks/*/agent/attempt_001/traces/trace_*.json"))
script_count = 0
wrapper_warning_steps = 0
system_instructions = set()
for trace_path in trace_files:
    assert str(trace_path.relative_to(ROOT)) in seal, trace_path
    trace = json.loads(trace_path.read_text())
    task_rows = []
    previous_failed_signature = None
    for step in trace["steps"]:
        if step.get("source") == "system":
            system_instructions.add(step["message"])
        calls = step.get("tool_calls", [])
        scripts = [call for call in calls if call.get("function_name") == "run_skill_script"]
        if not scripts:
            continue
        script_count += len(scripts)
        observation = unpack(step.get("observation", {}))
        objects = list(dicts(observation))
        pre = [value for value in objects if value.get("error_code") in {
            "INVALID_ARGUMENTS", "SKILL_NOT_FOUND", "SCRIPT_NOT_FOUND", "NO_CODE_EXECUTOR", "UNSUPPORTED_SCRIPT_TYPE",
        }]
        controllers = [value["budget_control"] for value in objects if isinstance(value.get("budget_control"), dict)]
        if any("No module named 'wrapt'" in str(value.get("stderr", "")) for value in objects):
            wrapper_warning_steps += 1
        if pre:
            for error in pre:
                errors[error["error_code"]] += 1
                messages[error.get("error", "")] += 1
            call = scripts[0]
            args = call.get("arguments", {})
            keys = set(args) if isinstance(args, dict) else set()
            label = "other"
            if "skill_name" not in keys:
                label = "missing_skill_name"
            elif "file_path" not in keys:
                label = "missing_file_path"
            elif args["skill_name"] != "budget-control":
                label = "wrong_skill_name"
            elif args["file_path"] != "scripts/control.py":
                label = "wrong_file_path"
            shapes[label] += len(pre)
            signature = json.dumps(args, sort_keys=True, ensure_ascii=False)
            repeated_failed_calls += signature == previous_failed_signature
            previous_failed_signature = signature
            example = {
                "trace": str(trace_path.relative_to(EXP)), "trace_sha256": sha(trace_path),
                "step_id": step["step_id"], "arguments": args,
                "errors": pre, "shape": label,
                "model_message": step.get("message", ""),
            }
            task_rows.append(example)
            if not any(item["shape"] == label for item in error_examples) or len(error_examples) < 12:
                error_examples.append(example)
        else:
            previous_failed_signature = None
        if controllers:
            args = scripts[0].get("arguments", {}).get("args", {})
            if isinstance(args, dict):
                execution_forms[type(args.get("request")).__name__] += 1
            for event in controllers:
                if event.get("status") == "rejected":
                    rejected[str(event.get("error"))] += 1
                    if len(controller_examples) < 10:
                        controller_examples.append({
                            "trace": str(trace_path.relative_to(EXP)), "step_id": step["step_id"],
                            "arguments": scripts[0].get("arguments"), "response": event,
                        })
    result_path = trace_path.parents[1] / "result.json"
    result = json.loads(result_path.read_text()) if result_path.exists() else {}
    evidence = result.get("control_evidence", {})
    events = evidence.get("responses", [])
    previous_closed = False
    for event in events:
        number, state = event["operation"], event["state"]
        issues = []
        if state["operations"] != number:
            issues.append("response_state_count_mismatch")
        if number >= 20 and not state["search_closed"]:
            issues.append("search_open_after_twenty")
        if number >= 12 and not state["body_changed"] and not state["search_closed"]:
            issues.append("search_open_after_twelve_without_body_change")
        if previous_closed and not state["search_closed"]:
            issues.append("closed_search_reopened")
        if previous_closed and event.get("op") in {"search", "find_files"} and event["status"] == "ok":
            issues.append("search_executed_after_closure")
        if state["extra_reads_used"] > 2:
            issues.append("extra_reads_exceeded")
        previous_closed = state["search_closed"]
        if issues:
            controller_rule_issues.append({"task": trace_path.stem, "operation": number, "issues": issues})
    assert len(events) == result["tool_calls"] == evidence["internal_operations"]
    rows.append({
        "instance_id": result.get("instance_id", trace_path.stem.removeprefix("trace_")),
        "state": result.get("state"), "resolved": result.get("resolved"),
        "outcome": result.get("outcome"), "timing": result.get("timing"),
        "script_requests": result.get("control_evidence", {}).get("script_requests"),
        "first_body_edit_operation": result.get("control_evidence", {}).get("first_body_edit_operation"),
        "pre_execution_errors": len(task_rows),
        "first_error": task_rows[0] if task_rows else None,
    })
report = {
    "observed_at": datetime.now(UTC).isoformat(), "kernel_version": 3,
    "generation_revision": "v3", "executed_source_sha256": manifest["contract"]["source_sha256"],
    "sealed_files_total": len(seal), "sealed_files_verified": len(seal) - len(missing),
    "missing_sealed_files": missing, "completed_trace_count": len(trace_files),
    "resolved_count": sum(row["resolved"] is True for row in rows),
    "outcomes": dict(Counter(row["outcome"] for row in rows)),
    "script_requests": script_count, "pre_execution_script_errors": dict(errors),
    "official_budgeted_calls": sum(json.loads((path.parents[1] / "result.json").read_text())["tool_calls"] for path in trace_files),
    "controller_rule_issues": controller_rule_issues,
    "pre_execution_error_messages": dict(messages), "pre_execution_argument_shapes": dict(shapes),
    "executed_request_value_types": dict(execution_forms),
    "consecutive_identical_failed_calls": repeated_failed_calls,
    "script_response_steps_with_wrapt_warning": wrapper_warning_steps,
    "controller_rejections": dict(rejected),
    "system_instruction_count": len(system_instructions),
    "system_instructions": sorted(system_instructions),
    "error_examples": error_examples, "controller_examples": controller_examples, "tasks": rows,
    "raw_pre_parser_model_responses_available": False,
}
started_without_result = []
for marker in ROOT.glob("tasks/*/agent/attempt_001/started.json"):
    if not marker.with_name("result.json").exists():
        started_without_result.append(json.loads(marker.read_text()))
report["started_without_result"] = started_without_result
report["started_task_count"] = len(trace_files) + len(started_without_result)
(EXP / "artifacts/investigation_v3.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
omit = {"tasks", "controller_examples", "error_examples", "system_instructions", "controller_rejections"}
print(json.dumps({key: value for key, value in report.items() if key not in omit}, ensure_ascii=False, indent=2))
for example in error_examples[:5]:
    print(json.dumps({key: value for key, value in example.items() if key not in {"model_message", "trace_sha256"}}, ensure_ascii=False)[:2500])
