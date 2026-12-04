"""Record the approved recovery and its observable limits, without remote actions."""

import json
import sys
from datetime import UTC, datetime
from pathlib import Path

experiment = Path(__file__).resolve().parents[2] / "experiments/exp005_external_rebench_edit_sft"
sys.path.insert(0, str(experiment))
import run_execution as execution  # noqa: E402

artifacts = execution.ARTIFACTS
receipt = json.loads((artifacts / "progress_recovery_20261017.json").read_text())
probe = json.loads((artifacts / "notebook_progress_probe_current.json").read_text())
heartbeat = json.loads((artifacts / "execution_heartbeat.json").read_text())


def log_events(name):
    events = []
    for line in (artifacts / name).read_text().splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict):
            events.append(row)
    return events


worker_events = log_events("kaggle_deps_worker_002_v3.log")
copy_events = log_events("kaggle_deps_saved_w1_002_v2.log")
completed = max(
    (row["completed"] for row in worker_events if row.get("stage") == "task_dependencies"),
    default=0,
)
observed_after = {
    "at_utc": datetime.now(UTC).isoformat(),
    "copy_finished_log": any(row.get("artifact_copy_finished") for row in copy_events),
    "copy_verified_files": max((row.get("verified_files", 0) for row in copy_events), default=0),
    "worker002_archive_git_verified": any("archive_git_verified" in row for row in worker_events),
    "worker002_task_counter": completed or None,
    "worker002_saved_baseline_counter": 36,
    "worker002_new_tasks_confirmed": completed > 36,
    "heartbeat_workers": heartbeat["workers"],
}
proof = {
    "recorded_at_utc": datetime.now(UTC).isoformat(),
    "diagnosis": (
        "Progress was unverified; a computation stall or platform root cause was not proven"
    ),
    "targets_before_recovery": [
        {
            "kernel": row["kernel"],
            "version": row["version"],
            "observed_at_utc": row["at_utc"],
            "remote_status": row["status"],
            "published_current_session_files": len(row["latest_published_outputs"]["files"]),
            "current_session_log_empty": row["latest_published_outputs"]["log"] == "",
            "live_get_log_http_status": 500,
            "post_log_http_status": row["version_log"]["http_status"],
        }
        for row in probe
    ],
    "user_confirmed_ui_logs_empty": True,
    "recovery": receipt,
    "new_monitor_pid": heartbeat["process_id"],
    "validation": {
        "tests_passed": 89,
        "ruff": "passed",
        "experiment_validation": "passed",
        "private_cpu_packages": "validated",
    },
    "progress_state_path": str(artifacts / "notebook_progress_state.json"),
    "repeat_retry_allowed": False,
    "observed_after": observed_after,
}
execution.record({"execution.progress_diagnosis_20261017": proof})

notes = experiment / "SESSION_NOTES.md"
text = notes.read_text()
heading = "### 2026-10-17 18:15 JST 進捗未確認の2本を承認後に再実行"
entry = (
    f"{heading}\n\n"
    "- `deps_worker_002 v2`と`deps_saved_w1_002 v1`はRUNNINGだったが、最新sessionの出力一覧・"
    "ログは空で、liveログAPIは500を返した。ユーザーも画面のログが空と確認した。"
    "旧worker002 v1の公開出力をv2の進捗とは扱わない。Notebook内の計算停止か"
    "Kaggle側の起動・保存処理の問題かは特定できていない。\n"
    "- ユーザーが対象2本の停止と各1回の再実行を明示承認した。APIはcancelに必要な"
    "session IDを返さず、画面操作toolもWSLパスエラーで利用できなかったため、"
    "ユーザーが画面で停止した。両方の`CANCEL_ACKNOWLEDGED`をAPIで照合してから再実行した。\n"
    "- 保存Notebookに開始時と検証・コピー件数のログを追加した。監視はversion別の件数増加を記録し、"
    "同じログの再取得・APIエラー・件数の減少で進捗時刻を更新しない。10分間件数増加を"
    "確認できない場合は「進捗未確認」とし、停止確定とは扱わない。\n"
    "- `CANCEL_ACKNOWLEDGED`を停止済みと認識しない不具合を修正した。再実行で置き換えた"
    "旧versionは生成物を消費したversionと分けて記録し、次の継続時に旧失敗版を拾い直さないよう修正した。\n"
    "- 新しい実行は`deps_saved_w1_002 v2`と`deps_worker_002 v3`。保存元worker001 v2の"
    "manifest SHA、worker002の保存済み36件と分割・準備実装のSHAを照合し、private・CPU・入力・"
    "固定Dockerをpush後にも確認した。継続プロセスを再接続した。version・PID・承認・実行時刻の正本は"
    "metricsの`execution.progress_recovery_20261017`と`execution.progress_diagnosis_20261017`。\n"
    "- 対象実験89テスト、Ruff、実験validator、2本のpackage metadata検査を通過。"
    "5分間隔の定期確認も処理件数の実測を読むよう更新した。再発時の自動再試行は承認しておらず、"
    "原因を報告する。\n\n"
)
if heading not in text:
    text = text.replace("## 次のアクション", entry + "## 次のアクション", 1)
    text = text.replace(
        "- Kaggle CPUの複数Notebookで外部課題の依存環境を並列に準備している。",
        "- Kaggle CPUで依存環境を準備中。進捗未確認だった2本を18:15 JSTに再実行した。"
        "再開後の実進捗はmetricsと下記の実行記録を参照する。",
        1,
    )
    text = text.replace(
        "1. [並列制御]",
        "1. 再実行した2本の起動ログ・処理件数・保存検証を確認する。同じ問題が再発した場合は"
        "再試行を繰り返さず報告する。[並列制御]",
        1,
    )
    notes.write_text(text)

result = experiment / "result.md"
text = result.read_text()
item = (
    "- 2026-10-17 18:15 JSTに、RUNNINGのまま実進捗を確認できなかった2本を"
    "ユーザー承認・手動停止後に再実行した。監視と保存処理のログ出力を修正したが、"
    "元セッションの無出力の原因は未特定。再開の証拠と限界はmetricsの"
    "`execution.progress_diagnosis_20261017`と[実行記録](SESSION_NOTES.md)を参照する。\n"
)
if item not in text:
    result.write_text(
        text.replace(
            "- 教師生成、GPU学習、課題全体の比較は未実行。",
            item + "- 教師生成、GPU学習、課題全体の比較は未実行。",
            1,
        )
    )
readme = experiment / "README.md"
text = readme.read_text()
text = text.replace(
    "- 次: Kaggle CPUの複数Notebookで外部課題の依存環境を並列に準備している。"
    "[実行記録](SESSION_NOTES.md)を参照する。",
    "- 次: 再実行した2本の実進捗と保存を確認し、Kaggle CPUで依存環境の準備を続ける。"
    "[実行記録](SESSION_NOTES.md#次のアクション)を参照する。",
)
readme.write_text(text)
print(json.dumps({"recorded": True, "observed_after": observed_after}))
