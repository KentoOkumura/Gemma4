"""Record the failed input handoff and verified monitoring repair."""

import json
import sys
from datetime import UTC, datetime
from pathlib import Path

root = Path(__file__).resolve().parents[2]
experiment = root / "experiments/exp005_external_rebench_edit_sft"
sys.path.insert(0, str(experiment))
import run_execution as execution  # noqa: E402

now = datetime.now(UTC).isoformat()
execution.record({
    "execution.handoff_monitor_repair": {
        "recorded_at": now,
        "failed_job": "deps_saved_w3_001",
        "failed_version": 1,
        "observed_failure": "Kaggle omitted the requested kernel source; copy failed with missing input",
        "upstream_states_observed": {f"deps_worker_{i:03d}": "COMPLETE" for i in range(1, 5)},
        "source_publication_check": True,
        "metadata_verify_attempts": execution.config()["runtime"]["kaggle_metadata_verify_attempts"],
        "resume_each_worker_after_verified_copy": True,
        "tests_passed": 78,
        "ruff_passed": True,
        "strict_validation_passed": True,
        "heartbeat_automation_id": "gemma4-exp005",
        "heartbeat_interval_minutes": 5,
    },
})
notes = experiment / "SESSION_NOTES.md"
text = notes.read_text()
entry = f"""### {now} 保存用Notebookの入力欠損と監視停止の修正

- ユーザーからKaggle上に実行中Notebookがないと指摘された。4本のworker v1は起動済みで、今回確認したKaggle APIではすべてCOMPLETEだった。一方、制御プロセスは11:19 JSTに`Kaggle metadata mismatch: kernel_sources`で停止していた。前回の監視再開後も正常な引き継ぎを持続できておらず、停止通知もなかった。
- deps_saved_w3_001 v1は元workerを要求していたが、pullしたmetadataのkernel_sourcesは空で、実行ログも入力未接続によるValueErrorだった。入力が省かれたKaggle側の直接原因は未確定。セル終了ログだけで保存へ進む経路があったため、Kaggle側の成功完了を確認してから保存先へ接続するよう修正した。metadata不一致は設定回数だけ再取得し、不一致を無視しない。
- コピー後は同じworkerの続きを先に起動し、他workerの保存を待たせない。既存の失敗copyだけを失敗として記録し、成功したworkerを再実行せずに保存・続行を再開した。最新の開始時刻とversionはmetricsのjob記録を参照する。
- 対象テスト、Ruff、strict実験検査を通過。セル完了ログがあってもRUNNING/UNKNOWNなら保存を開始しないこと、入力metadataの一時的な欠落を再取得し、持続する不一致は拒否することを検証した。検証値はmetricsの`execution.handoff_monitor_repair`を正とする。
- 同じチャットにCodexの定期確認`gemma4-exp005`を追加した。通常のKaggle状態確認に加え、別途5分ごとに監視PID、heartbeat、Kaggle状態、保存・次version開始の停止を照合する。変化がなく対応不要なら通知しない。停止、失敗、復旧、工程完了、ユーザー対応が必要な変化だけを通知する。同じ原因の再停止は再起動を繰り返さない。ローカル資源を使う定期確認のため、PCとアプリの稼働が必要（[公式手順](https://developers.openai.com/training/walkthroughs/scheduled-tasks)）。

"""
text = text.replace("## 次のアクション", entry + "## 次のアクション", 1)
text = text.replace(
    "1. 現行のKaggle依存準備の出力保存後、[並列制御](parallel_dependencies.py)で課題を分割して処理する。保存済み結果を引き継ぎ、全範囲が終わった時点で次へ進む。設定はconfig、実行証拠はmetricsを参照する。",
    "1. [並列制御](parallel_dependencies.py)で各workerの生成物保存・検証・次versionへの続行を進める。設定はconfig、実際のjobと定期確認の設定はmetricsを参照し、全範囲が終わった時点で次へ進む。",
)
notes.write_text(text)
print(json.dumps({"recorded": now, "automation_id": "gemma4-exp005"}))
