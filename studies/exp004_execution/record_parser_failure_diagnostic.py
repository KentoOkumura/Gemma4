"""Record verified v11 diagnostic results without changing representative scores."""

import copy
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
ID = "parser_failure_tasks_text_request_v1"
RUN = "inference_v11_parser_failure_text_diagnostic"


def main():
    path = EXP / "metrics.json"
    metrics = json.loads(path.read_text())
    before = copy.deepcopy(metrics)
    readout_path = EXP / "artifacts/parser_failure_text_v1_readout.json"
    readout = json.loads(readout_path.read_text())
    audit_path = EXP / "artifacts/kaggle_inference_v11/download_audit.json"
    audit = json.loads(audit_path.read_text())
    assert readout["summary"]["states"] == {"finished": 4}
    assert readout["events"]["parser_input"] == readout["events"]["parser_output"] == 112
    assert readout["events"]["request"] == readout["events"]["response"] == 122
    assert readout["array_parser_calls"] == 0 and not readout["incomplete_requests"]
    assert readout["http_trace_calls_matched"] == 109
    assert readout["text_request_calls"] == readout["script_requests"] == 98
    assert readout["official_compile"]["passed"]
    assert readout["request_counts_reconciled_in_readout"]
    assert all(row["first_body_edit_operation"] is not None for row in readout["task_results"])
    public_tasks = [
        {key: value for key, value in row.items() if key != "script_errors"}
        for row in readout["task_results"]
    ]
    evidence = {
        "observed_at": datetime.now(UTC).isoformat(),
        "worker_status": "COMPLETE",
        "execution_finished": True,
        "execution_finished_normally": True,
        "all_first_attempts_finished": True,
        "finished_at": readout["finished_at"],
        "performance_result": False,
        "summary": readout["summary"],
        "task_results": public_tasks,
        "model_generation_started": True,
        "gpus": readout["gpus"],
        "notebook_runtime_seconds": readout["notebook_runtime_seconds"],
        "session_main_pipeline_elapsed_seconds": readout["session_main_pipeline_elapsed_seconds"],
        "raw_events": readout["events"],
        "parser_progress_guard_enabled": False,
        "parser_hang_observed": False,
        "parser_replays_matched": readout["parser_replays_matched"],
        "array_parser_calls": 0,
        "max_parser_seconds": readout["max_parser_seconds"],
        "http_trace_calls_matched": readout["http_trace_calls_matched"],
        "script_requests": 98,
        "text_request_calls": 98,
        "pre_execution_argument_errors": readout["pre_execution_argument_errors"],
        "request_decode_rejections": readout["request_decode_rejections"],
        "official_budget_rejected_requests": readout["official_budget_rejected_requests"],
        "request_counts_reconciled_in_readout": True,
        "unparsed_tool_marker_responses": readout["unparsed_tool_marker_responses"],
        "incomplete_requests": [],
        "accepted_agent_files_identical": True,
        "all_tasks_reached_source_edit": True,
        "official_compile_passed": True,
        "selected_task_files_verified": audit["selected_task_files_verified"],
        "raw_capture_files_verified": audit["raw_capture_files_verified"],
        "readout": str(readout_path.relative_to(EXP)),
        "readout_sha256": hashlib.sha256(readout_path.read_bytes()).hexdigest(),
        "download_audit": str(audit_path.relative_to(EXP)),
        "scope": (
            "Four task-level first attempts; no claim of hidden-set safety or performance gain."
        ),
        "remaining_model_call_errors": True,
    }
    metrics["evidence"]["execution_runs"][RUN].update(evidence)
    metrics["evidence"]["diagnostics"][ID].update(evidence)
    metrics["status"] = "debug_completed"
    for key in ("cv", "public_lb", "private_lb", "submissions"):
        assert metrics.get(key) == before.get(key)
    for key in (
        "development_evaluation",
        "representative_score",
        "saved_exp001_full129_comparison",
    ):
        assert metrics["evidence"].get(key) == before["evidence"].get(key)
    path.write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n")
    print(
        json.dumps(
            {
                "run": RUN,
                "worker_status": "COMPLETE",
                "parser_hang_observed": False,
                "resolved": 2,
                "task_count": 4,
                "past_performance_unchanged": True,
            }
        )
    )


if __name__ == "__main__":
    main()
