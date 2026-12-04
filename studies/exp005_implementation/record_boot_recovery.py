"""Record one authorized monitor restart after a confirmed host reboot."""

import fcntl
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

experiment = Path(__file__).resolve().parents[2] / "experiments/exp005_external_rebench_edit_sft"
sys.path.insert(0, str(experiment))
import run_execution as execution  # noqa: E402

artifacts = experiment / "artifacts"
heartbeat = json.loads((artifacts / "execution_heartbeat.json").read_text())
boot_id = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
boot_epoch = next(
    int(line.split()[1])
    for line in Path("/proc/stat").read_text().splitlines()
    if line.startswith("btime ")
)
boot_at = datetime.fromtimestamp(boot_epoch, UTC)
if boot_at <= datetime.fromisoformat(heartbeat["at"]):
    raise RuntimeError("Host boot must be newer than the stopped controller heartbeat")
try:
    os.kill(heartbeat["process_id"], 0)
except ProcessLookupError:
    pass
else:
    raise RuntimeError("Previous PID is present; inspect its identity before recovery")

proof = artifacts / f"monitor_recovery_boot_{boot_id}.json"
if proof.exists():
    raise RuntimeError("Restart already prepared for this boot; do not repeat automatically")
with (artifacts / "execution.lock").open("a+") as lock:
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    item = {
        "checked_at_utc": datetime.now(UTC).isoformat(),
        "previous_process_id": heartbeat["process_id"],
        "previous_heartbeat": heartbeat,
        "previous_process_present": False,
        "execution_lock_available": True,
        "host_boot_id": boot_id,
        "host_boot_at_utc": boot_at.isoformat(),
        "cause": "Host reboot occurred after the last controller heartbeat",
        "prior_unknown_exit_same_cause_confirmed": False,
        "restart_attempts_authorized": 1,
        "restart_verification": "pending",
        "command": "uv run python experiments/exp005_external_rebench_edit_sft/run_execution.py --detach",
        "existing_kaggle_jobs_repush": False,
        "local_heavy_processing": False,
    }
    execution.save(proof, item)
    execution.record(
        {"execution.monitor_recoveries." + boot_id: {
            "checked_at_utc": item["checked_at_utc"],
            "host_boot_at_utc": item["host_boot_at_utc"],
            "previous_process_id": item["previous_process_id"],
            "evidence": str(proof.relative_to(experiment)),
            "restart_limit": 1,
        }}
    )
    notes = experiment / "SESSION_NOTES.md"
    entry = (
        "### 2026-10-17 13:33 JST 監視停止とWSL起動時刻の照合\n\n"
        "- 旧監視PIDと親プロセスが存在せず、実行ロックも解放されていた。"
        "OSの起動時刻は最終heartbeatより後だったため、WSL再起動で監視が失われたと判断した。"
        "Kaggleではworker001/002 v2がRUNNING、worker003/004 v2と保存Notebook2本がCOMPLETEだった。\n"
        "- 過去の原因不明終了と同じ原因だった証拠はない。今回のbootでは承認済み継続処理を一度だけ再開する。"
        "既存Notebookは再pushせず、保存済みmanifestと検証結果を照合して次versionへ進める。"
        "再開後のPID・Kaggle状態はmetricsのexecution.monitor_recoveriesが参照する証拠へ保存する。\n\n"
    )
    notes.write_text(notes.read_text().replace("## 次のアクション", entry + "## 次のアクション", 1))
print(proof)
