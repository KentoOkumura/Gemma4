"""Record verified v8 results while preserving prior scores and submission evidence."""

import copy
from datetime import UTC, datetime

from prepare_v14_resume import DEST, EXP, save, sha
from readout_v15_results import BASE, OUT, read

RUN = "inference_v15_full_generation_v8_resume"


def main():
    path = EXP / "metrics.json"
    metrics = read(path)
    before = copy.deepcopy(metrics)
    report_path = EXP / "artifacts/v15_final_readout.json"
    report = read(report_path)
    audit = read(BASE / "download_full_audit.json")
    status_log = DEST / "final_status.log"
    assert "KernelWorkerStatus.COMPLETE" in status_log.read_text()
    assert report["new_tasks_finished"] == 4 and report["new_tasks_resolved"] == 2
    assert report["summary"]["resolved"] == 43
    assert report["all_first_attempts_verified"] and audit["full_checkpoint_verified"]
    assert not report["unmatched_parser_requests"] and not report["requests_without_response"]
    assert report["raw_events"]["parser_input"] == report["raw_events"]["parser_output"] == 98
    run = metrics["evidence"]["execution_runs"][RUN]
    if "startup_observation" not in run:
        run["startup_observation"] = {
            key: run.get(key)
            for key in ("worker_status", "observed_at", "model_generation_started", "gpus")
        }
    run.update({k: v for k, v in report.items() if k != "saved_exp001_comparison"})
    run.update(
        worker_status="COMPLETE",
        worker_status_evidence=str(status_log.relative_to(EXP)),
        execution_finished=True,
        execution_finished_normally=True,
        notebook_execution_observed=True,
        model_generation_started=True,
        full_checkpoint_verified=True,
        tasks_finished=128,
        tasks_interrupted=1,
        tasks_unattempted=0,
        all_task_states_finalized=True,
        all_tasks_finished=False,
        all_resume_input_sha_verified_on_kaggle=True,
        started_task_ids=[r["instance_id"] for r in report["new_task_results"]],
        capture_plugin_installed=report["raw_events"]["capture_installed"] == 1,
        parser_guard_installed=False,
        retained_finished_tasks_in_log=124,
        retained_interrupted_task_ids_in_log=["rich_3067"],
        result_readout=str(report_path.relative_to(EXP)),
        result_readout_sha256=sha(report_path),
        download_audit=str((BASE / "download_full_audit.json").relative_to(EXP)),
    )
    revision = metrics["evidence"].setdefault("generation_revisions", {}).setdefault("v8", {})
    revision["development_evaluation"] = {
        "variants": {
            "budget_control_local_edit": {
                "summary": report["summary"],
                "primary_attempt": 1,
                "error": None,
                "manifest": str((OUT / "manifest.json").relative_to(EXP)),
                "task_results": str((OUT / "task_results.json").relative_to(EXP)),
                "source_run": RUN,
                "all_task_states_finalized": True,
            }
        }
    }
    comparison = report["saved_exp001_comparison"]
    revision["saved_exp001_full129_comparison"] = comparison | {
        "artifact": report["comparison_artifact"],
        "artifact_sha256": sha(EXP / report["comparison_artifact"]),
    }
    revision["result_readout"] = str(report_path.relative_to(EXP))
    revision["saved_exp004_eight_minute_comparison"] = report[
        "saved_exp004_eight_minute_comparison"
    ]
    revision["finished_task_timing_sum_seconds"] = report["finished_task_timing_sum_seconds"]
    revision["time_budget_assessment"] = report["time_budget_assessment"]
    revision["evaluated_agent_zip"] = read(BASE / "agent_zip_audit.json")
    revision["decision"] = "pending_user_decision"
    metrics["evidence"]["kaggle"].update(
        execution_run=RUN,
        resource="NvidiaL4",
        gpus=report["gpus"],
        worker_status="COMPLETE",
        execution_finished=True,
        notebook_runtime_seconds=None,
        observed_at=datetime.now(UTC).isoformat(),
    )
    metrics["status"] = "debug_completed"
    metrics["notes"] = (
        "7分設定v8の公開評価は43/129（128終了・初回中断1）。8分設定v7は42、保存済みexp001は54。"
        "version 15の再開4課題は2解決、parser停止なし。"
        "終了128課題の生成は41,814.47秒。中断課題と共通準備を含まずhidden時間内終了は未確認。"
        "予算差と生成の変動があり、精度改善の因果効果は未確定。"
        "代表CV欄は旧v6の46/129を保持。7分設定の公式提出・採否・実験完了は未判断。"
    )
    for key in ("cv", "public_lb", "private_lb", "submissions"):
        assert metrics.get(key) == before.get(key)
    for key in (
        "diagnostics",
        "development_evaluation",
        "representative_score",
        "saved_exp001_full129_comparison",
    ):
        assert metrics["evidence"].get(key) == before["evidence"].get(key)
    assert (
        metrics["evidence"]["generation_revisions"]["v7"]
        == before["evidence"]["generation_revisions"]["v7"]
    )
    save(path, metrics)
    save(
        DEST / "completion.json",
        {
            "observed_at": datetime.now(UTC).isoformat(),
            "execution_run": RUN,
            "worker_status": "COMPLETE",
            "readout": str(report_path.relative_to(EXP)),
            "readout_sha256": sha(report_path),
            "adoption_decision": "pending",
        },
    )
    print("Recorded v15 COMPLETE: 43/129; 7-minute v8 versus 8-minute v7=42 and exp001=54")


if __name__ == "__main__":
    main()
