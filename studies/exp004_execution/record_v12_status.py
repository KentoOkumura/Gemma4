"""Record the interrupted v12 execution without changing prior performance results."""

import copy
import hashlib
import json
from pathlib import Path

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
READOUT = EXP / "artifacts/kaggle_inference_v12/status_readout.json"


def main():
    readout = json.loads(READOUT.read_text())
    assert readout["worker_status"] == "CANCEL_ACKNOWLEDGED"
    assert readout["manifest_verified"] and readout["logged_results_match_saved_results"]
    assert readout["log_finished_tasks"] == 117 and readout["log_resolved_tasks"] == 36
    assert readout["started_without_result"][0]["instance_id"] == "rich_3052"
    path = EXP / "metrics.json"
    metrics = json.loads(path.read_text())
    before = copy.deepcopy(metrics)
    run = metrics["evidence"]["execution_runs"]["inference_v12_full_generation_v7_text_request"]
    run.update(
        observed_at=readout["observed_at"],
        worker_status=readout["worker_status"],
        execution_finished=True,
        execution_finished_normally=False,
        all_tasks_finished=False,
        model_generation_started=True,
        finished_tasks=117,
        resolved_tasks=36,
        started_without_result=readout["started_without_result"],
        unstarted_tasks=11,
        summary=readout["summary"],
        pre_execution_argument_errors=readout["log_pre_execution_errors"],
        tasks_with_source_edit=readout["log_tasks_with_source_edit"],
        failure_message=readout["failure_message"],
        stop_reason_confirmed=readout["stop_reason_confirmed"],
        stop_reason_inference=readout["stop_reason_inference"],
        shared_server_failure_in_log=readout["log_has_shared_server_failure"],
        parser_hang_assessment="No evidence in retrieved logs; terminal raw capture not verified",
        unavailable_outputs=readout["unavailable_outputs"],
        notebook_runtime_seconds=None,
        quota_at_check=readout["quota_at_check"],
        status_readout=str(READOUT.relative_to(EXP)),
        status_readout_sha256=hashlib.sha256(READOUT.read_bytes()).hexdigest(),
        checkpoint_verification_scope="Manifest, aggregate results, selected started markers",
        full_checkpoint_verified=False,
    )
    metrics["status"] = "failed"
    for key in ("cv", "public_lb", "private_lb", "submissions"):
        assert metrics.get(key) == before.get(key)
    for key in ("diagnostics", "development_evaluation", "saved_exp001_full129_comparison"):
        assert metrics["evidence"].get(key) == before["evidence"].get(key)
    path.write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n")
    print("Recorded interrupted v12: 117 finished, 36 resolved, 1 interrupted, 11 unstarted")


if __name__ == "__main__":
    main()
