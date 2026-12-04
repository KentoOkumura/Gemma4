"""Record the first worker001 v5 progress warning without restarting jobs."""

import json
import sys
from pathlib import Path

experiment = Path(__file__).resolve().parents[2] / "experiments/exp005_external_rebench_edit_sft"
sys.path.insert(0, str(experiment))
import run_execution as execution  # noqa: E402

observation = json.loads(Path("/tmp/exp005-heartbeat-1230.json").read_text())
jobs = {row["kind"]: row for row in observation["jobs"]}
assert observation["controller_alive"]
assert jobs["deps_worker_001"]["version"] == 5
assert jobs["deps_worker_001"]["progress"]["counter"] == 14
assert jobs["deps_worker_001"]["progress"]["attention_required"]
receipt = json.loads(
    (execution.ARTIFACTS / "kaggle_metadata/deps_worker_005-v1-preserved.json").read_text()
)
observation.update(
    controller_os_lock_confirmed=True,
    worker005_preserved=receipt,
    worker001_last_task_snapshot="alteryx__evalml-4233",
    worker001_stall_confirmed=False,
    install_command_timeout_seconds=1800,
    remote_cancellations_sent=0,
    controller_restarts=0,
    first_notification_of_worker001_v5_progress_warning=True,
)
execution.save(execution.ARTIFACTS / "monitor_observation_20261017T1230.json", observation)
execution.record(
    {
        "execution.monitor_observations.20261017T1230": observation,
        "execution.progress_notifications.deps_worker_001_v5": {
            "at_utc": observation["checked_at_utc"],
            "classification": "progress_unverified",
            "counter": 14,
            "stall_confirmed": False,
        },
    }
)
notes = experiment / "SESSION_NOTES.md"
heading = "### 2026-10-17 21:30 JST worker001 v5の件数更新未確認と保存継続"
entry = f"""{heading}

- worker001 v5は最後に14件を観測した21:09:58から約20分、件数更新がない。
  最終出力は`alteryx__evalml-4233`のsnapshot SHA検証。ログAPIの通信エラーはない。
  依存インストールは出力を終了まで保持し、各コマンドの上限は1,800秒である。
  最終出力の後は展開・環境作成・依存処理があるため、実際にどこにいるかと停止は未確定。
  今回、進捗未確認として初めて通知する。同一状態を再通知・自動再実行しない。
- worker003 v6は35件、worker004 v7は43件へ増加。worker005 v1の39件はmanifest SHAと
  保存receiptを検証後、21:29:46 JSTにv2へ続行した。v2の新件数はまだなく、v1と混ぜない。
- worker006 v1はGit構築・検証済みで課題件数は未観測。PID22033とOSロックは正常。
  取消・再起動は行っていない。証拠は[metrics.json](metrics.json)の
  `evidence.execution.monitor_observations.20261017T1230`。

"""
text = notes.read_text()
if heading not in text:
    notes.write_text(text.replace("## 次のアクション", entry + "## 次のアクション", 1))
