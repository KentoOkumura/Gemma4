"""Record recovered task progress and version-specific checkpoint continuation."""

import hashlib
import json
import sys
from pathlib import Path

experiment = Path(__file__).resolve().parents[2] / "experiments/exp005_external_rebench_edit_sft"
sys.path.insert(0, str(experiment))
import run_execution as execution  # noqa: E402

artifacts = execution.ARTIFACTS
observation = json.loads(Path("/tmp/exp005-heartbeat-1305.json").read_text())
jobs = {row["kind"]: row for row in observation["jobs"]}
assert observation["controller_alive"] and not observation["progress_attention_required"]
assert jobs["deps_worker_006"]["version"] == 1
assert jobs["deps_worker_006"]["progress"]["counter"] == 40
assert jobs["deps_worker_001"]["version"] == 6
content = (artifacts / "kaggle_metadata/deps_worker_001-v5-manifest.json").read_bytes()
manifest = json.loads(content)
receipt = json.loads((artifacts / "kaggle_metadata/deps_worker_001-v5-preserved.json").read_text())
assert manifest["processed_issues"] == 32
assert hashlib.sha256(content).hexdigest() == receipt["manifest_sha256"]
observation.update(
    controller_os_lock_confirmed=True,
    worker001_v5_saved_manifest=receipt,
    worker001_v5_progress_warning_resolved=True,
    worker006_v1_task_progress_confirmed=True,
    observed_processed_lower_bound=observation["inherited_processed_issues"]
    + sum(
        max(row["saved_processed_issues"], row["progress"]["counter"] or 0) for row in jobs.values()
    ),
    remote_cancellations_sent=0,
    controller_restarts=0,
)
execution.save(artifacts / "monitor_observation_20261017T1305.json", observation)
execution.record(
    {
        "execution.monitor_observations.20261017T1305": observation,
        "execution.progress_notifications.deps_worker_001_v5": {
            "at_utc": observation["checked_at_utc"],
            "classification": "resolved_by_saved_progress",
            "previous_counter": 14,
            "saved_counter": 32,
            "next_version": 6,
        },
        "execution.worker002_v4_replacement.progress_confirmed": {
            "at_utc": observation["checked_at_utc"],
            "kind": "deps_worker_006",
            "version": 1,
            "counter": 40,
            "log": "artifacts/kaggle_deps_worker_006_v1.log",
            "root_cause_of_old_v4": "unresolved",
        },
    }
)
notes = experiment / "SESSION_NOTES.md"
heading = "### 2026-10-17 22:05 JST worker001の件数更新と代替worker006の課題処理を確認"
entry = f"""{heading}

- worker001 v5は14件から32件へ進み、保存manifestとreceiptのSHAが一致した。
  保存検証後、22:01:40 JSTにv6を開始。前回の件数更新未確認は解消した。
  v6の課題件数はまだ未観測で、v5の32件をv6の新規進捗とは扱わない。
- worker002 v4の代替worker006 v1で38→39→40件とcheckpoint SHA更新を確認。
  起動ログだけだった状態から、実際の課題処理を確認できた。旧v4の原因は未特定。
- worker003 v7は50件、worker004 v8は57件、worker005 v2は72件。
  これらは各分割内の累積件数。保存済み805件を一度だけ加えた観測下限は
  {observation["observed_processed_lower_bound"]} / 5,219件。教師生成・学習はまだ未開始。
- 全5本RUNNING、PID22033とOSロック正常。保存後の次version開始も継続しており、
  cancel・監視の再起動・修正は不要だった。実行証拠は[metrics.json](metrics.json)の
  `evidence.execution.monitor_observations.20261017T1305`を参照する。

"""
text = notes.read_text()
if heading not in text:
    notes.write_text(text.replace("## 次のアクション", entry + "## 次のアクション", 1))
print(
    json.dumps(
        {
            "recorded": True,
            "observed_processed_lower_bound": observation["observed_processed_lower_bound"],
        }
    )
)
