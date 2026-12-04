"""Record all-worker progress and resolution of the worker004 warning."""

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
observation = json.loads(Path("/tmp/exp005-monitor-20261018T0523.json").read_text())
inventory = json.loads((artifacts / "output_inventory_20261018T0523.json").read_text())
workers = [row for row in observation["jobs"] if row["kind"].startswith("deps_worker_")]
assert observation["controller_alive"] and observation["process_id"] == 17158
assert not observation["progress_attention_required"]
os.kill(observation["process_id"], 0)
for row in inventory["observations"]:
    assert row["matches_latest_version"]
preserved = {}
for kind, version, processed in (("deps_worker_001", 10, 256), ("deps_worker_006", 6, 278)):
    prefix = artifacts / "kaggle_metadata" / f"{kind}-v{version}"
    receipt = json.loads(prefix.with_name(prefix.name + "-preserved.json").read_text())
    manifest = prefix.with_name(prefix.name + "-manifest.json").read_bytes()
    assert hashlib.sha256(manifest).hexdigest() == receipt["manifest_sha256"]
    assert json.loads(manifest)["processed_issues"] == processed
    preserved[kind] = {"version": version, "processed_issues": processed, **receipt}
observation.update(
    version_pinned_inventory=inventory,
    os_lock_pid_confirmed=17158,
    saved_processed_issues=observation["inherited_processed_issues"]
    + sum(row["saved_processed_issues"] for row in workers),
    observed_processed_lower_bound=observation["inherited_processed_issues"]
    + sum(max(row["saved_processed_issues"], row["progress"]["counter"] or 0) for row in workers),
    total_issues=5219,
    verified_preservations=preserved,
    action="observe_only_no_restart_push_or_cancel",
)
execution.save(artifacts / "monitor_observation_20261018T0525.json", observation)
execution.record(
    {
        "execution.monitor_observations.20261018T0525": observation,
        "execution.progress_notifications.deps_worker_004_v14": {
            "state": "resolved",
            "resolved_at": observation["checked_at_utc"],
            "counter": 339,
        },
    }
)
entry = (
    "2026-10-18 14:25 JST確認: worker004 v14は314→339件へ進み、前回の進捗未確認は解消した。"
    "新しい課題処理とcheckpoint SHA更新を確認し、手動再起動はしていない。"
    "worker001はv10の256件を保存検証後v11へ進み260件、006はv6の278件を保存検証後v7へ進み294件。"
    "003 v13は246件、005 v8は335件。全5本で現versionの実際の課題件数増加を確認し、"
    "version指定APIでも最新versionとRUNNINGを照合。保存用w1_010は1,926ファイル、"
    "w6_006は6,651ファイルの検証完了ログとmanifest SHAが一致した。"
    "PID17158の実在・OSロック保持・約35秒前のheartbeatを確認。"
    "旧範囲805件を一度だけ加算し、保存検証済み2,191件、ログを含む処理下限2,279件、全5,219件。"
    "進捗警告・失敗・保存後の続行停止はなく、追加再起動・push・cancelは不要。"
    "証拠はmetricsの`execution.monitor_observations.20261018T0525`と"
    "`artifacts/monitor_observation_20261018T0525.json`を参照。\n\n"
)
notes = experiment / "SESSION_NOTES.md"
text = notes.read_text()
if "2026-10-18 14:25 JST確認:" not in text:
    notes.write_text(text.replace("## 次のアクション\n\n", "## 次のアクション\n\n" + entry, 1))
print(
    json.dumps(
        {
            key: observation[key]
            for key in ("saved_processed_issues", "observed_processed_lower_bound", "action")
        }
    )
)
