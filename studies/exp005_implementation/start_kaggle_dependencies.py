"""Start Kaggle CPU preparation and hand off the existing local worker."""

import json
import os
import re
import signal
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

root = Path(__file__).resolve().parents[2]
experiment = root / "experiments/exp005_external_rebench_edit_sft"
sys.path.insert(0, str(experiment))
from run_execution import ARTIFACTS, ENV, event, make, record  # noqa: E402

old_pid = 10993
make("prepare-kaggle-notebooks", "EXTRA_ARGS=--notebook dependencies --no-src --run-on-push")
package = experiment / "kaggle/dependencies"
metadata = json.loads((package / "kernel-metadata.json").read_text())
assert metadata["is_private"] is True
assert metadata["enable_gpu"] is False and metadata["enable_tpu"] is False
assert metadata["enable_internet"] is True and metadata.get("machine_shape") is None
assert metadata["model_sources"] == []
assert metadata["dataset_sources"] == []
print(json.dumps({"dependency_pre_push_resource": metadata}), flush=True)
notes = experiment / "SESSION_NOTES.md"
entry = (
    "### " + datetime.now(UTC).isoformat() + " Kaggle CPU移行のpush前確認\n\n"
    "- dependencies Notebookはprivate、CPU、GPU/TPU無効、internet有効。"
    "固定Dockerイメージとcompetitionの接続を生成metadataで確認した。"
    "seed Datasetは作成受付後もAPIで403となり、v1では入力接続が拒否された。"
    "追加メタデータを同梱し、固定版Parquetから元の課題一覧を再構成してSHA一致を必須とする。"
    "CPUのためGPU quotaは消費せず、quota照会は不要。学習条件と対照の再学習なしを維持する。\n\n"
)
notes.write_text(notes.read_text().replace("## 次のアクション", entry + "## 次のアクション", 1))
pushed = make("push-kaggle-notebook", "NOTEBOOK=dependencies")
match = re.search(r"Kernel version (\d+) successfully pushed", pushed.stdout)
if not match:
    raise RuntimeError("Kaggle did not confirm the dependency kernel version")
version = int(match.group(1))
event(
    "notebook_started",
    kind="dependencies",
    kernel=metadata["id"],
    version=version,
    metadata=metadata,
)
record({"execution.dependency_preparation.state": "starting_on_kaggle", "execution.stop_reason": None}, status="running")
receipt = ARTIFACTS / "kaggle_metadata" / f"dependencies-v{version}"
subprocess.run(
    ["uv", "run", "kaggle", "kernels", "pull", metadata["id"], "-p", str(receipt), "-m"],
    cwd=root,
    env=ENV,
    check=True,
)
remote = json.loads((receipt / "kernel-metadata.json").read_text())
for key in (
    "enable_gpu",
    "enable_internet",
    "dataset_sources",
    "kernel_sources",
    "competition_sources",
    "docker_image",
):
    if remote[key] != metadata[key]:
        raise RuntimeError("Kaggle resource/source mismatch: " + key)
log = ARTIFACTS / f"kaggle_dependencies_v{version}.log"
with log.open("w") as stream:
    monitor = subprocess.Popen(
        ["uv", "run", "kaggle", "kernels", "logs", "-f", metadata["id"]],
        cwd=root,
        env=ENV,
        stdout=stream,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )
    while True:
        text = log.read_text()
        if "PapermillExecutionError" in text:
            raise RuntimeError("Kaggle dependency preparation failed; inspect " + str(log))
        if '"snapshot_sha256_verified"' in text:
            break
        if monitor.poll() is not None:
            raise RuntimeError("The dependency log stream ended before preparation started")
        time.sleep(10)
    os.killpg(monitor.pid, signal.SIGTERM)
    monitor.wait()
old_cmdline = Path(f"/proc/{old_pid}/cmdline")
if old_cmdline.exists():
    if str(experiment / "run_execution.py").encode() not in old_cmdline.read_bytes():
        raise RuntimeError("The old PID belongs to a different process")
    os.kill(old_pid, signal.SIGTERM)
    for _ in range(30):
        if not old_cmdline.exists():
            break
        time.sleep(1)
    if old_cmdline.exists():
        raise RuntimeError("The old local worker has not stopped")
event(
    "notebook_started",
    kind="dependencies",
    kernel=metadata["id"],
    version=version,
    metadata=metadata,
)
record(
    {
        "execution.dependency_preparation": {
            "state": "running_on_kaggle",
            "kernel": metadata["id"],
            "version": version,
            "runtime_verified": True,
            "local_preparation_stopped": True,
            "consumed_versions": [],
        },
        "execution.runner.state": "handoff_to_kaggle_monitor",
        "execution.stop_reason": None,
        "execution.dependency_preparation.source_transport": "notebook_bootstrap_with_exact_metadata_sha",
    },
    status="running",
)
subprocess.run(
    ["uv", "run", "python", str(experiment / "run_execution.py"), "--detach"],
    cwd=root,
    env=ENV,
    check=True,
)
print(
    json.dumps(
        {"kaggle_dependency_handoff_complete": True, "kernel": metadata["id"], "version": version}
    ),
    flush=True,
)
