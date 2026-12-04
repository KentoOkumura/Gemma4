"""Audit saved final exp004 results without changing generation or grading."""

import argparse
import hashlib
import json
import runpy
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
BASE = EXP / "artifacts/kaggle_inference_v10"
OUT = BASE / "artifacts/full_generation_v6/budget_control_local_edit"
OLD = EXP / "artifacts/kaggle_inference_v9/artifacts/full_generation_v6/budget_control_local_edit"
CONTROL = EXP / "artifacts/kaggle_control_v2/artifacts/budget_fit"
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--full-audit", action="store_true")
args = parser.parse_args()


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


records = read(OUT / "task_results.json")
summary = read(OUT / "summary.json")
manifest = read(OUT / "manifest.json")
rows = {r["instance_id"]: r for r in records}
old = {r["instance_id"]: r for r in read(OLD / "task_results.json") if r["state"] == "finished"}
assert len(rows) == len(records) == 129
assert list(rows) == manifest["contract"]["task_ids"]
assert all(r["state"] == "finished" for r in records)
assert all(rows[key] == value for key, value in old.items())
assert sum(r["resolved"] for r in records) == summary["resolved"] == 46
assert any(h["previous_manifest_sha256"] == sha(OLD / "manifest.json") and h["previous_manifest"] == read(OLD / "manifest.json") for h in manifest["resume_history"])
new = [r for r in records if r["instance_id"] not in old]
control = {r["instance_id"]: r for r in read(CONTROL / "task_results.json") if r["state"] == "finished"}
assert len(control) == 49
control_contract = read(CONTROL / "manifest.json")["contract"]
condition_fields = ["common_contract", "tasks_sha256", "task_ids", "gpus", "python", "official_versions", "installed_versions", "inputs", "wheelhouse", "model"]
comparison_helpers = runpy.run_path(str(EXP / "compare_runs.py"), run_name="result_audit_comparison")
try:
    comparison_helpers["verify_parser_conditions"]([read(CONTROL / "manifest.json"), manifest])
except ValueError as error:
    parser_condition_error = str(error)
else:
    raise AssertionError("Different parser conditions were not rejected")
errors = Counter()
for row in records:
    errors.update(row["control_evidence"]["pre_execution_script_errors"])
session = next((OUT / "sessions").glob("*/finished.json")).parent
runtime = read(session / "runtime.json")
finished = read(session / "finished.json")
assert runtime["session_budget_seconds"] is None
assert runtime["new_task_start_deadline_seconds"] is None
assert finished["summary"] == summary
report = {
    "observed_at": datetime.now(UTC).isoformat(), "kernel_version": 10,
    "summary": summary, "new_tasks_finished": len(new), "new_tasks_resolved": sum(r["resolved"] for r in new),
    "retained_tasks": len(old), "retained_rows_identical": True,
    "previous_manifest_identical": True, "session": session.name,
    "finished_at": finished["finished_at"], "runtime": runtime,
    "notebook_runtime_seconds": None,
    "session_main_pipeline_elapsed_seconds": (datetime.fromisoformat(finished["finished_at"]) - datetime.strptime(session.name, "%Y-%m-%dT%H-%M-%S.%f+00-00").replace(tzinfo=UTC)).total_seconds(),
    "official_compile_passed": read(OUT / "official_compile.json")["passed"],
    "pre_execution_script_errors": dict(errors),
    "tasks_with_pre_execution_script_errors": sum(bool(r["control_evidence"]["pre_execution_script_errors"]) for r in records),
    "official_budgeted_calls": sum(r["control_evidence"]["official_budgeted_calls"] for r in records),
    "internal_operations": sum(r["control_evidence"]["internal_operations"] for r in records),
    "counting_difference_ids": [r["instance_id"] for r in records if r["control_evidence"]["counting_differences"]],
    "possible_control_bypass_ids": [r["instance_id"] for r in records if r["control_evidence"]["potential_control_bypass_lines"]],
    "control_integrity_unverified_ids": [r["instance_id"] for r in records if not comparison_helpers["control_integrity_verified"](r["control_evidence"])],
    "without_control_response_ids": [r["instance_id"] for r in records if not r["control_evidence"]["control_established"]],
    "tasks_with_body_change": sum(bool(r["control_evidence"]["body_changed_at_last_operation"]) for r in records),
    "time_seconds": {key: sum(r["timing"].get(key, 0) for r in records) for key in ("task_total_seconds", "agent_seconds", "generation_pipeline_seconds", "verification_seconds")},
    "saved_control_reference": {
        "common_tasks": len(control), "control_resolved": sum(r["resolved"] for r in control.values()),
        "candidate_resolved": sum(rows[key]["resolved"] for key in control),
        "candidate_only": [key for key in control if rows[key]["resolved"] and not control[key]["resolved"]],
        "control_only": [key for key in control if control[key]["resolved"] and not rows[key]["resolved"]],
        "manifest_fields_equal": {key: manifest["contract"][key] == control_contract[key] for key in condition_fields},
        "equal_parser_conditions": False, "comparison_rejected_reason": parser_condition_error,
        "causal_improvement_claim_allowed": False,
    },
    "full_checkpoint_audited": False,
}
capture_files = sorted((session / "raw_calls").glob("capture-*.jsonl"))
if capture_files:
    raw_seal = read(session / "raw_calls_sha256.json")
    events = Counter()
    nonprogress = {}
    responses = {}
    requests_in_order = []
    parser_installs = []
    for path in capture_files:
        assert sha(path) == raw_seal[path.name]
        with path.open() as handle:
            for line in handle:
                event = json.loads(line)
                kind = event["event"]
                rid = event.get("request_id")
                events[kind] += 1
                if kind == "parser_progress_guard_installed":
                    parser_installs.append(event)
                elif kind == "request":
                    requests_in_order.append(rid)
                elif kind == "parser_nonprogress":
                    nonprogress[rid] = event
                elif kind == "response":
                    choices = event.get("response", {}).get("choices", [])
                    responses[rid] = {"recorded_at": event["recorded_at"], "tool_call_count": sum(len(c.get("message", {}).get("tool_calls") or []) for c in choices)}
    guarded = []
    for rid, event in nonprogress.items():
        index = requests_in_order.index(rid)
        later = next((other for other in requests_in_order[index + 1:] if other in responses), None)
        guarded.append({"request_id": rid, "recorded_at": event["recorded_at"], "partial": event["partial"], "response": responses.get(rid), "later_request_responded": later})
    health = [json.loads(line) for line in (session / "server_health.jsonl").read_text().splitlines()]
    report["parser_guard"] = {"raw_capture_files_sha_verified": True, "events": dict(events), "installations": parser_installs, "nonprogress_requests": guarded, "health_records": len(health), "health_failure_records": [r for r in health if r.get("healthy") is False]}

if args.full_audit:
    audit = read(BASE / "download_full_audit.json")
    assert audit["full_checkpoint_verified"]
    nb = runpy.run_path(str(EXP / f"{EXP.name}_inference.py"), run_name="final_checkpoint_audit")
    assert sha(EXP / f"{EXP.name}_inference.py") == manifest["contract"]["source_sha256"]
    inventory = nb["validate_checkpoint"](OUT)
    assert inventory == read(OUT / "checkpoint_sha256.json")
    trace_mismatches = []
    junit_files = 0
    for row in records:
        directory = nb["attempt_dir"](OUT, row["instance_id"])
        assert read(directory / "result.json") == row
        started = read(directory / "started.json")
        assert started["attempt"] == 1 and started["instance_id"] == row["instance_id"]
        assert sha(directory / "agent.patch") == row["agent_patch_sha256"]
        if nb["inspect_control_trace"](directory, row["tool_calls"]) != row["control_evidence"]:
            trace_mismatches.append(row["instance_id"])
        for name, digest in row["junit_files"].items():
            path = directory / "junit" / name
            assert sha(path) == digest
            ET.fromstring(path.read_bytes())
            junit_files += 1
        task = SimpleNamespace(instance_id=row["instance_id"], repo=row["repo"])
        for mode in ("gold", "empty"):
            reused = nb["primary_record"](OUT, task, mode)
            assert reused["state"] == "finished"
            if mode == "gold":
                assert reused["resolved"]
    assert not trace_mismatches, trace_mismatches
    anomalies = read(EXP / "artifacts/v10_count_differences.json")
    assert all(r.get("interpretation") and r["trace_available"] for r in anomalies)
    report["counting_difference_review"] = [{k: v for k, v in r.items() if k not in {"operation_responses", "steps_without_controller_response"}} for r in anomalies]
    report.update(full_checkpoint_audited=True, checkpoint_files_verified=len(inventory), task_results_verified=129, first_attempts_verified=129, task_trace_recalculations_matched=129, junit_xml_files_verified=junit_files)

destination = EXP / "artifacts/v10_final_readout.json"
destination.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
print(json.dumps(report, ensure_ascii=False, indent=2))
