"""Record bounded progress evidence without inferring task counts from warnings."""

import json
import re
from pathlib import Path

import run_comparison_v13_20261107 as run


def main():
    state = run.load(run.STATE)
    assert state["version"] == 3 and state["adapter_version"] == 13
    log = Path(state["log_path"])
    assert run.sha(log) == state["log_sha256"]
    snapshot = run.ART / "inference_v3_progress_20261107T103019.log"
    snapshot.write_bytes(log.read_bytes())
    events = state["startup_events"]
    variants = [event for event in events if event["stage"] == "comparison_variant_started"]
    serving = next(event for event in events if event["stage"] == "comparison_serving_ready")
    inventory = state["remote"]["output_inventory"]
    assert inventory["files"] == [] and not inventory["has_more"]
    progress = {
        "observed_at_jst": state["observed_at_jst"],
        "kernel": state["kernel"],
        "version": 3,
        "adapter_version": 13,
        "remote_status": state["remote"]["version_status"]["status"],
        "log_path": str(snapshot),
        "log_sha256": run.sha(snapshot),
        "inputs_verified": state["input_verification_confirmed"],
        "adapter_probability_check_verified": serving["probability_check"]["verified"],
        "last_variant_started": variants[-1],
        "published_output_file_count": 0,
        "completed_task_count": None,
        "resolved_task_count": None,
        "paired_effect": None,
        "count_limitation": "No per-task completion counts in live log; v3 output unpublished.",
        "unchanged_log_since_jst": "2026-11-07T10:27:25.834315+09:00",
        "unchanged_log_confirmed": state["log_sha256"]
        == "7752ffd66bacc4309cb7e403ebb9d65752c89e629494076dad991b1cbc9bda54",
        "distinct_sandbox_warning_ids": len(
            set(re.findall(r"ensurepip unavailable in sandbox ([a-z0-9-]+)", log.read_text()))
        ),
        "sandbox_warning_ids_are_not_task_counts": True,
        "local_observer_repaired": "memory_mib -> memory_total_mib; Ruff and observe passed",
        "kaggle_job_changed": False,
    }
    path = run.ART / "progress_20261107T103019.json"
    run.execution.save(path, progress)
    run.execution.record({"execution.comparison_v13_20261107.progress": progress})
    run.note(
        f"{progress['observed_at_jst']} 比較v3はRUNNING。入力SHA照合・v13の128ステップ・"
        "L4×4・adapterによる出力確率の変化を確認し、base条件の開始ログあり。"
        "10:27と10:30のログは同一。課題別完了件数・正解数はログに出ず、"
        "v3公開出力もないため未確認であり、停止確定とはしない。"
        "ensurepip警告の識別子数を課題件数へ換算しない。"
        "ローカル観測処理のGPU項目名を修正し、Ruff検査と観測・記録を正常終了。"
        "[詳細](artifacts/comparison_v13_20261107/progress_20261107T103019.json)。",
        "比較v3の新しい課題別結果・公開出力を確認し、両条件が揃ってから効果を判定する。"
        "定期監視はPAUSED。",
    )
    print(json.dumps(progress, ensure_ascii=False))


if __name__ == "__main__":
    main()
