"""Save bounded monitoring evidence after the worker input-limit repair."""

import importlib
import json
import sys
from pathlib import Path

experiment = Path(__file__).resolve().parents[2] / "experiments/exp005_external_rebench_edit_sft"
sys.path.insert(0, str(experiment))
execution = importlib.import_module("run_execution")
observation = json.loads(Path("/tmp/exp005-monitor-after-input-fix-final.json").read_text())
inventory = json.loads(
    (execution.ARTIFACTS / "input_limit_repair_output_inventory_20261018.json").read_text()
)
observation["version_pinned_inventory"] = inventory
observation["os_lock_pid_confirmed"] = 13410
observation["saved_processed_issues"] = 2034
observation["total_issues"] = 5219
execution.save(execution.ARTIFACTS / "monitor_input_fix_20261018T0407.json", observation)
execution.record(
    {
        "execution.monitor_observations.20261018T0407": observation,
        "execution.progress_notifications.deps_worker_001_v10": {
            "state": "progress_unverified",
            "notified_at": inventory["checked_at_utc"],
            "counter": None,
            "last_stage": "archive_git_verified",
            "version_pinned_output_file_count": 0,
            "stall_confirmed": False,
        },
        "execution.progress_notifications.deps_worker_004_v13": {
            "state": "resolved",
            "resolved_at": observation["checked_at_utc"],
            "counter": 299,
        },
    }
)
notes = experiment / "SESSION_NOTES.md"
entry = (
    "2026-10-18 13:07 JST復旧後確認: version指定の状態・出力一覧APIで5本の最新versionを照合。"
    "worker005 v7と006 v6はGit構築・検証の実ログがあり、003 v12は起動約2分でログ未取得"
    "（ログAPI 500）。004 v13は271→299件へ増加した。001 v10は起動約32分でGit検証後の"
    "課題件数が未観測となり、初回の進捗未確認として通知する。全5本のversion指定公開出力は0件。"
    "停止は確定しておらず追加cancel/retryはしない。PID13410の実在・OSロック保持を確認。"
    "保存検証済み件数は旧範囲805件を一度だけ含め2,034/5,219件。"
    "構造化証拠はmetricsの`execution.monitor_observations.20261018T0407`を参照。\n\n"
)
text = notes.read_text()
notes.write_text(text.replace("## 次のアクション\n\n", "## 次のアクション\n\n" + entry, 1))
