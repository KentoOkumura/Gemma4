"""Record worker003 task progress recovery and the new worker004 counter warning."""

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
observation = json.loads(Path("/tmp/exp005-monitor-20261018T0453.json").read_text())
inventory = json.loads((artifacts / "output_inventory_20261018T0453.json").read_text())
workers = [row for row in observation["jobs"] if row["kind"].startswith("deps_worker_")]
assert observation["controller_alive"] and observation["process_id"] == 17158
os.kill(observation["process_id"], 0)
for row in inventory["observations"]:
    assert row["matches_latest_version"]
receipt = json.loads((artifacts / "kaggle_metadata/deps_worker_005-v7-preserved.json").read_text())
manifest = (artifacts / "kaggle_metadata/deps_worker_005-v7-manifest.json").read_bytes()
assert hashlib.sha256(manifest).hexdigest() == receipt["manifest_sha256"]
assert json.loads(manifest)["processed_issues"] == 305
observation.update(
    version_pinned_inventory=inventory,
    os_lock_pid_confirmed=17158,
    saved_processed_issues=observation["inherited_processed_issues"]
    + sum(row["saved_processed_issues"] for row in workers),
    observed_processed_lower_bound=observation["inherited_processed_issues"]
    + sum(max(row["saved_processed_issues"], row["progress"]["counter"] or 0) for row in workers),
    total_issues=5219,
    verified_worker005_preservation=receipt,
    action="observe_only_no_restart_push_or_cancel",
)
execution.save(artifacts / "monitor_observation_20261018T0454.json", observation)
execution.record(
    {
        "execution.monitor_observations.20261018T0454": observation,
        "execution.worker003_v12_retry_20261018.task_counter_confirmed": True,
        "execution.worker003_v12_retry_20261018.confirmed_task_counter": 244,
        "execution.worker003_v12_retry_20261018.progress_confirmed_at": observation[
            "checked_at_utc"
        ],
        "execution.progress_notifications.deps_worker_003_v13": {
            "state": "resolved",
            "resolved_at": observation["checked_at_utc"],
            "counter": 244,
        },
        "execution.progress_notifications.deps_worker_004_v14": {
            "state": "progress_unverified",
            "notified_at": inventory["checked_at_utc"],
            "counter": 314,
            "last_stage": "snapshot_sha256_verified",
            "last_instance_id": "alteryx__evalml-4220",
            "version_pinned_output_file_count": 0,
            "stall_confirmed": False,
        },
    }
)
entry = (
    "2026-10-18 13:54 JST確認: 再実行worker003 v13は保存済み237件から244件へ進み、"
    "課題の処理とcheckpoint更新を確認。再実行後の実処理未確認は解消した。"
    "worker005 v7は305件で保存しmanifest SHA・コピー検証後にv8へ自動続行。"
    "worker006 v6は278件で終了し、保存用w6_006 v1はファイル検証件数の増加を確認。"
    "worker001 v10は245件。worker004 v14は314件の後、alteryx__evalml-4220のsnapshot検証が最後で、"
    "新しい課題件数を約16分確認できていない。version指定APIでもv14 RUNNING・公開出力0件。"
    "1コマンドのinstall timeoutは1,800秒で、現在の内部処理位置や停止は確定しない。"
    "初回の件数進捗未確認として通知し、追加再実行はしない。PID17158とOSロックは正常。"
    "13:54時点の保存検証済み2,104件、ログを含む処理下限2,191件、全5,219件。"
    "旧範囲805件は一度だけ加算。証拠はmetricsの`execution.monitor_observations.20261018T0454`と"
    "`artifacts/monitor_observation_20261018T0454.json`を参照。\n\n"
)
notes = experiment / "SESSION_NOTES.md"
text = notes.read_text()
if "2026-10-18 13:54 JST確認:" not in text:
    notes.write_text(text.replace("## 次のアクション\n\n", "## 次のアクション\n\n" + entry, 1))
print(
    json.dumps(
        {
            key: observation[key]
            for key in ("saved_processed_issues", "observed_processed_lower_bound", "action")
        }
    )
)
