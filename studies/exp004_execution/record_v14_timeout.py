"""Record the v14 timeout and preserved first attempts without changing budgets."""

import copy
import hashlib
import json
from pathlib import Path

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
ROOT = EXP / "artifacts/kaggle_inference_v14"


def main():
    readout_path = ROOT / "status_readout.json"
    readout = json.loads(readout_path.read_text())
    download_path = ROOT / "download_full_audit.json"
    download = json.loads(download_path.read_text())
    assert readout["worker_status"] == "CANCEL_ACKNOWLEDGED"
    assert readout["manifest_verified"] and readout["logged_results_match_saved_results"]
    assert download["full_checkpoint_verified"] and download["all_finished_result_rows_identical"]
    assert download["finished_tasks"] == readout["log_finished_tasks"] == 124
    assert download["resolved_tasks"] == readout["log_resolved_tasks"] == 41
    assert download["interrupted_tasks"] == readout["started_without_result"] == ["rich_3067"]
    assert download["pending_task_ids"] == readout["unstarted_task_ids"]
    assert len(download["pending_task_ids"]) == 4
    path = EXP / "metrics.json"
    metrics = json.loads(path.read_text())
    before = copy.deepcopy(metrics)
    key = "inference_v14_full_generation_v8_seven_minutes"
    run = metrics["evidence"]["execution_runs"][key]
    run.update(
        observed_at=readout["observed_at"],
        worker_status=readout["worker_status"],
        worker_status_evidence=str(readout_path.relative_to(EXP)),
        execution_finished=True,
        execution_finished_normally=False,
        all_tasks_finished=False,
        model_generation_started=True,
        runtime_input_sha_checks_passed_before_generation=True,
        finished_tasks=124,
        resolved_tasks=41,
        started_without_result=download["interrupted_tasks"],
        unstarted_tasks=4,
        unstarted_task_ids=download["pending_task_ids"],
        saved_summary=readout["summary"],
        reconciled_first_attempt_states={"finished": 124, "interrupted": 1, "unattempted": 4},
        failure_message=readout["failure_message"],
        user_reported_timeout=True,
        stop_reason_confirmed_by_api=readout["api_stop_reason_confirmed"],
        stop_reason_assessment=readout["stop_reason_assessment"],
        parser_hang_assessment=(
            "No evidence in retrieved notebook/server logs. Server responses continue until "
            "00:42:27 UTC; terminal raw-call files were not audited."
        ),
        last_server_health=readout["last_server_health"],
        finished_task_timing_sum_seconds=readout["finished_task_timing_sum_seconds"],
        session_setup_to_first_task_seconds=readout["session_setup_to_first_task_seconds"],
        session_start_to_last_task_start_seconds=readout[
            "session_start_to_last_task_start_seconds"
        ],
        between_task_overhead_seconds=readout["between_task_overhead_seconds"],
        task_timeout_count=readout["task_session_timeout_count"],
        max_agent_seconds=readout["max_agent_seconds"],
        notebook_runtime_seconds=None,
        quota_at_check=readout["quota_at_check"],
        status_readout=str(readout_path.relative_to(EXP)),
        status_readout_sha256=hashlib.sha256(readout_path.read_bytes()).hexdigest(),
        full_checkpoint_verified=True,
        checkpoint_download_audit=str(download_path.relative_to(EXP)),
        checkpoint_download_audit_sha256=hashlib.sha256(download_path.read_bytes()).hexdigest(),
        checkpoint_files_preserved=download["downloaded_files"],
        checkpoint_files_verified=download["checkpoint_files_verified"],
        unavailable_outputs=readout["unavailable_outputs"],
        official_time_budget_source="https://www.kaggle.com/competitions/gemma-4-developer-agent/overview",
        official_time_budget_scope=(
            "12 hours across task patch generation including sandbox setup and excluding patch "
            "validation; rechecked using official Overview web search on 2026-10-31 JST."
        ),
        official_time_budget_compliance_confirmed=False,
    )
    metrics["status"] = "failed"
    for name in ("cv", "public_lb", "private_lb", "submissions"):
        assert metrics.get(name) == before.get(name)
    for other, value in before["evidence"]["execution_runs"].items():
        if other != key:
            assert metrics["evidence"]["execution_runs"][other] == value
    assert metrics["evidence"].get("generation_revisions") == before["evidence"].get(
        "generation_revisions"
    )
    path.write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n")
    print("Recorded v14 timeout: 124 finished, 41 resolved, 1 interrupted, 4 unstarted")


if __name__ == "__main__":
    main()
