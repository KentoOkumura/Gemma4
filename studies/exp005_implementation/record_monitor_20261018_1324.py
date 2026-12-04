"""Record version-specific progress and the first worker003 v12 warning."""

import hashlib
import importlib
import json
import os
import sys
from pathlib import Path

experiment = Path(__file__).resolve().parents[2] / "experiments/exp005_external_rebench_edit_sft"
sys.path.insert(0, str(experiment))
execution = importlib.import_module("run_execution")
artifacts = execution.ARTIFACTS
observation = json.loads(Path("/tmp/exp005-monitor-20261018T0423.json").read_text())
inventory = json.loads((artifacts / "output_inventory_20261018T0423.json").read_text())
workers = [row for row in observation["jobs"] if row["kind"].startswith("deps_worker_")]
assert observation["controller_alive"] and observation["process_id"] == 13410
os.kill(observation["process_id"], 0)
for row in inventory["observations"]:
    assert row["matches_latest_version"]
manifest_path = artifacts / "kaggle_metadata/deps_worker_004-v13-manifest.json"
receipt = json.loads((artifacts / "kaggle_metadata/deps_worker_004-v13-preserved.json").read_text())
assert hashlib.sha256(manifest_path.read_bytes()).hexdigest() == receipt["manifest_sha256"]
assert json.loads(manifest_path.read_text())["processed_issues"] == 310
observation.update(
    version_pinned_inventory=inventory,
    os_lock_pid_confirmed=13410,
    saved_processed_issues=observation["inherited_processed_issues"]
    + sum(row["saved_processed_issues"] for row in workers),
    observed_processed_lower_bound=observation["inherited_processed_issues"]
    + sum(max(row["saved_processed_issues"], row["progress"]["counter"] or 0) for row in workers),
    total_issues=5219,
    verified_worker004_preservation=receipt,
    action="observe_only_no_restart_push_or_cancel",
)
execution.save(artifacts / "monitor_observation_20261018T0424.json", observation)
execution.record(
    {
        "execution.monitor_observations.20261018T0424": observation,
        "execution.progress_notifications.deps_worker_001_v10": {
            "state": "resolved",
            "resolved_at": observation["checked_at_utc"],
            "counter": 222,
        },
        "execution.progress_notifications.deps_worker_003_v12": {
            "state": "progress_unverified",
            "notified_at": inventory["checked_at_utc"],
            "counter": None,
            "execution_output_seen": False,
            "version_pinned_output_file_count": 0,
            "stall_confirmed": False,
        },
    }
)
notes = experiment / "SESSION_NOTES.md"
entry = (
    "2026-10-18 13:24 JST確認: worker001 v10は222件まで処理し、前回の進捗未確認は解消。"
    "入力選別修正後のworker005 v7は279→293件、006 v6は243→254件へ進んだ。"
    "004 v13は310件で保存し、w4_013 v1で1,309ファイルのコピー検証・manifest SHA一致を確認後、"
    "13:22 JSTにv14を自動開始した。003 v12は起動約18分で実行出力も件数も未観測となり、"
    "初回の進捗未確認として通知。ログAPIは500、別のversion指定状態・出力一覧APIでも"
    "v12 RUNNING・公開出力0件・保存ログ参照なしを確認した。停止は確定していない。"
    "PID13410とOSロックは正常。保存検証済み2,078件、現versionのログを含む処理下限2,121件"
    "（全5,219件、旧範囲805件は一度だけ加算）。手動再起動・push・cancelは行わない。"
    "証拠はmetricsの`execution.monitor_observations.20261018T0424`と"
    "`artifacts/monitor_observation_20261018T0424.json`を参照。\n\n"
)
text = notes.read_text()
if "2026-10-18 13:24 JST確認:" not in text:
    notes.write_text(text.replace("## 次のアクション\n\n", "## 次のアクション\n\n" + entry, 1))
print(
    json.dumps(
        {
            key: observation[key]
            for key in ("saved_processed_issues", "observed_processed_lower_bound", "action")
        }
    )
)
