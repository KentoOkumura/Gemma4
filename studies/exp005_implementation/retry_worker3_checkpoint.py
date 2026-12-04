"""One-time recovery of the confirmed failed worker003 checkpoint copy.

Only the local controller is interrupted. Remote jobs are never cancelled.
The existing controller consumes the new copy after its current copy finishes.
"""

import hashlib
import json
import os
import signal
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

root = Path(__file__).resolve().parents[2]
experiment = root / "experiments/exp005_external_rebench_edit_sft"
sys.path.insert(0, str(experiment))
import run_execution as execution  # noqa: E402

kind = "deps_saved_w3_001"
source = "kentookumura/exp005-external-rebench-edit-sft-deps-worker-003"
metrics = json.loads((experiment / "metrics.json").read_text())
latest = max(
    metrics["evidence"]["execution"]["jobs"][kind].values(), key=lambda row: row["version"]
)
if latest["version"] != 1 or latest.get("outcome") != "failed":
    raise RuntimeError("This one-time recovery requires the recorded failed v1")
for kernel, required in ((latest["kernel"], "ERROR"), (source, "COMPLETE")):
    actual = execution.kaggle_kernel_state(kernel)
    if actual != required:
        raise RuntimeError(f"Refusing recovery: {kernel} is {actual}, expected {required}")
value = execution.config()
if value["runtime"]["kaggle"][kind]["kernel_sources"] != [source]:
    raise RuntimeError("The retry must attach the original worker003 output")
manifest = (
    execution.ARTIFACTS
    / "kaggle_outputs/deps_worker_003-v1/artifacts/task_dependencies/input_manifest.json"
)
expected = value["external_data"]["checkpoint_copies"][kind]["manifest_sha256"]
if hashlib.sha256(manifest.read_bytes()).hexdigest() != expected:
    raise RuntimeError("The source manifest identity changed")

heartbeat = json.loads((execution.ARTIFACTS / "execution_heartbeat.json").read_text())
pid = heartbeat["process_id"]
command = Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")
if str(experiment / "run_execution.py").encode() not in command:
    raise RuntimeError("The heartbeat PID is not the expected local controller")
os.kill(pid, signal.SIGTERM)
deadline = time.monotonic() + 45
while Path(f"/proc/{pid}").exists():
    if time.monotonic() >= deadline:
        raise RuntimeError("The old controller has not exited; no new job was pushed")
    time.sleep(1)

with execution.execution_lock(execution.ARTIFACTS / "execution.lock"):
    # Recheck while holding the same lock used by the normal dispatcher.
    execution.wait_for_source_publication(source)
    try:
        metadata, version = execution.start_notebook(kind)
    except Exception as error:
        execution.event("execution_stopped", kind=kind, error=str(error))
        raise
    now = datetime.now(UTC).isoformat()
    execution.record(
        {
            "execution.checkpoint_recovery": {
                "at": now,
                "kind": kind,
                "failed_version": 1,
                "retry_version": version,
                "source_kernel": source,
                "manifest_sha256": expected,
                "remote_input_metadata_verified": True,
                "copy_completion_verified": False,
                "reason": (
                    "User requested recovery of the failed copy without waiting for worker001 copy"
                ),
            },
            "execution.stop_reason": None,
        },
        status="running",
    )
    notes = experiment / "SESSION_NOTES.md"
    entry = (
        f"### {now} worker003の保存失敗を先に再実行\n\n"
        "- ユーザーの指摘で、対策コードの追加後もdeps_saved_w3_001 v1の再実行が"
        "worker001保存の終了待ちだったことを確認した。v1の実ログは入力未接続のValueError。"
        "対策済みと復旧確認済みを区別する。\n"
        "- ローカル制御プロセスを一時停止し、同じ実行ロック下で失敗した保存Notebookだけを"
        "新versionへ再pushした。元worker003の成功終了とmanifest SHAを照合し、"
        "push後のmetadataに元workerが接続されていることを確認した。"
        "今回の復旧は進行中の保存Notebookと並行して行い、既存Kaggleジョブのcancelや"
        "成功済みworkerの再実行はしていない。全ファイルのコピー完了確認は継続処理で行う。\n"
        "- 定期確認の読み取り対象へ未完了・失敗した保存Notebookも加え、"
        "最新イベントにない保存失敗を監視結果から落とさないようにした。\n\n"
    )
    notes.write_text(notes.read_text().replace("## 次のアクション", entry + "## 次のアクション", 1))

subprocess.run(
    ["uv", "run", "python", str(experiment / "run_execution.py"), "--detach"],
    cwd=root,
    env=execution.ENV,
    check=True,
)
print(
    json.dumps(
        {"retry_version": version, "input_verified": True, "controller_restart_requested": True}
    )
)
