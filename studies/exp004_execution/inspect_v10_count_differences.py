"""Inspect only the two task traces with operation-count discrepancies."""

import hashlib
import json
from pathlib import Path

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
OUT = EXP / "artifacts/kaggle_inference_v10/artifacts/full_generation_v6/budget_control_local_edit"
rows = json.loads((OUT / "task_results.json").read_text())
reports = []


def unpack(value):
    if isinstance(value, str):
        try:
            return unpack(json.loads(value))
        except (ValueError, TypeError):
            return value
    if isinstance(value, list):
        return [unpack(v) for v in value]
    if isinstance(value, dict):
        return {k: unpack(v) for k, v in value.items()}
    return value


def controls(value):
    found = []
    if isinstance(value, dict):
        if isinstance(value.get("budget_control"), dict):
            found.append(value["budget_control"])
        for item in value.values():
            found.extend(controls(item))
    elif isinstance(value, list):
        for item in value:
            found.extend(controls(item))
    return found


for row in rows:
    evidence = row["control_evidence"]
    if not evidence["counting_differences"]:
        continue
    iid = row["instance_id"]
    key = hashlib.sha256(iid.encode()).hexdigest()[:24]
    directory = OUT / "tasks" / key / "agent/attempt_001"
    report = {"instance_id": iid, "resolved": row["resolved"], "outcome": row["outcome"], "error_message": row["error_message"], "timing": row["timing"], "counts": {key: evidence[key] for key in ("all_tool_requests", "script_requests", "official_budgeted_calls", "internal_operations", "pre_execution_script_errors", "counting_differences")}, "trace_available": False, "steps_without_controller_response": [], "operation_responses": []}
    for relative, digest in evidence["trace_sha256"].items():
        path = directory / relative
        if not path.is_file():
            continue
        assert hashlib.sha256(path.read_bytes()).hexdigest() == digest
        report["trace_available"] = True
        trace = json.loads(path.read_text())
        for index, step in enumerate(trace.get("steps", [])):
            calls = [c for c in step.get("tool_calls", []) if c.get("function_name") == "run_skill_script"]
            if not calls:
                continue
            observation = unpack(step.get("observation", {}))
            found = controls(observation)
            report["operation_responses"].extend({"step": index, "operation": c.get("operation"), "op": c.get("op"), "status": c.get("status"), "error": c.get("error")} for c in found)
            if not found:
                report["steps_without_controller_response"].append({"step": index, "calls": calls, "observation": observation})
    if report["trace_available"]:
        assert len(report["steps_without_controller_response"]) == 1
        step = report["steps_without_controller_response"][0]
        content = step["observation"]["content"]
        if iid == "fastapi_14851":
            assert row["outcome"] == "timeout"
            assert evidence["official_budgeted_calls"] == evidence["internal_operations"] + 1
            assert step["observation"]["extra"]["elapsed_s"] >= 480
            assert content["stdout"] == ""
            report["interpretation"] = "Officially charged final edit has no controller response at the 8-minute timeout; observed internal count is only the maximum returned operation number."
            report["response_missing_at_timeout"] = 1
            report["controller_execution_of_missing_operation_verified"] = False
        elif iid == "fastapi_15800":
            assert content["stderr"]["error_type"] == "BudgetExceeded"
            assert evidence["internal_operations"] == evidence["official_budgeted_calls"] == 28
            report["interpretation"] = "The 29th script request was rejected by the official budget check after 28 consumed calls; the trace summary does not classify BudgetExceeded as a pre-execution rejection."
            report["official_budget_rejected_requests"] = 1
    reports.append(report)
(EXP / "artifacts/v10_count_differences.json").write_text(json.dumps(reports, ensure_ascii=False, indent=2) + "\n")
for report in reports:
    print(json.dumps({k: v for k, v in report.items() if k not in {"operation_responses", "steps_without_controller_response"}}, ensure_ascii=False))
