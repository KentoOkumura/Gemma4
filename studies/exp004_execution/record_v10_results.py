"""Record the verified full run; leave experiment adoption/completion to the user."""

import json
from datetime import UTC, datetime
from pathlib import Path

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
RUN = "inference_v10_full_generation_v6_parser_guard"
metrics_path = EXP / "metrics.json"
metrics = json.loads(metrics_path.read_text())
readout = json.loads((EXP / "artifacts/v10_final_readout.json").read_text())
audit = json.loads((EXP / "artifacts/kaggle_inference_v10/download_full_audit.json").read_text())
assert readout["full_checkpoint_audited"] and audit["full_checkpoint_verified"]
assert readout["first_attempts_verified"] == 129
assert readout["retained_rows_identical"] and readout["previous_manifest_identical"]
guard = readout["parser_guard"]
assert len(guard["nonprogress_requests"]) == guard["events"]["parser_nonprogress"] == 4
assert all(row["response"]["tool_call_count"] == 0 and row["later_request_responded"] for row in guard["nonprogress_requests"])
run = metrics["evidence"]["execution_runs"][RUN]
if "startup_observation" not in run:
    run["startup_observation"] = {key: run.get(key) for key in ("observed_at", "started_task_ids", "new_finished_task_ids", "new_task_results", "new_resolved_tasks", "source_log_sha256")}
    for key in ("started_task_ids", "new_finished_task_ids", "new_task_results", "new_resolved_tasks"):
        run.pop(key, None)
run.update(
    observed_at=datetime.now(UTC).isoformat(), worker_status="COMPLETE", execution_finished=True,
    finished_at=readout["finished_at"], summary=readout["summary"],
    tasks_finished=129, tasks_unattempted=0, new_tasks_finished=112, new_tasks_resolved=41,
    retained_tasks=17, retained_task_rows_identical=True, previous_manifest_sha256_verified=True,
    checkpoint_files_verified=audit["checkpoint_files_verified"], raw_capture_files_verified=audit["raw_files_verified"],
    all_task_evidence_files_downloaded=True, task_trace_recalculations_matched=readout["task_trace_recalculations_matched"],
    junit_xml_files_verified=readout["junit_xml_files_verified"], parser_guard_runtime=guard,
    notebook_runtime_seconds=readout["notebook_runtime_seconds"], session_main_pipeline_elapsed_seconds=readout["session_main_pipeline_elapsed_seconds"],
    result_readout="artifacts/v10_final_readout.json", download_audit="artifacts/kaggle_inference_v10/download_full_audit.json",
    counting_difference_review="artifacts/v10_count_differences.json", counting_difference_ids=readout["counting_difference_ids"],
    pre_execution_script_errors=readout["pre_execution_script_errors"], tasks_with_pre_execution_script_errors=readout["tasks_with_pre_execution_script_errors"],
    official_budgeted_calls=readout["official_budgeted_calls"], internal_operations=readout["internal_operations"],
    saved_control_reference=readout["saved_control_reference"],
)
metrics["evidence"]["full_generation_v6"] = {
    "summary": readout["summary"], "summary_source_run": RUN, "current_run": RUN,
    "candidate_measurement_complete": True, "same_condition_comparison_complete": False,
    "performance_interpretation_allowed": False,
    "reason": "All 129 candidate first attempts verified; saved control has 49 finished tasks and different parser conditions, so superiority is not established.",
    "final_readout": "artifacts/v10_final_readout.json",
}
metrics["evidence"]["parser_stop_remedy"].update(
    kaggle_parser_guard_verified=True, kaggle_execution_finished=True,
    kaggle_nonprogress_events=4, all_guarded_requests_returned=True,
    later_responses_observed_after_each_guard=True,
    runtime_evidence=f"evidence.execution_runs.{RUN}.parser_guard_runtime",
)
metrics["evidence"]["kaggle"].update(worker_status="COMPLETE", execution_finished=True, notebook_runtime_seconds=None)
metrics["evidence"]["representative_score"] = {
    "source_run": RUN, "kind": "public_development_first_attempt_resolution_rate",
    "denominator": 129, "resolved": 46, "parser_conditions_mixed_across_sessions": True,
    "official_submission_score": False,
}
metrics_path.write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n")
print(json.dumps({"worker_status": "COMPLETE", "resolved": 46, "denominator": 129, "checkpoint_files_verified": audit["checkpoint_files_verified"], "adoption_decision": "pending"}))
