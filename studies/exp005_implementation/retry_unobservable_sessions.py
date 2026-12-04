"""One approved retry after the user cancelled exactly two unobservable sessions.

This script never cancels Kaggle jobs and refuses repeat invocations after a push attempt.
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

from kaggle.api.kaggle_api_extended import KaggleApi
from kagglesdk.kernels.types.kernels_api_service import ApiGetKernelRequest

experiment = Path(__file__).resolve().parents[2] / "experiments/exp005_external_rebench_edit_sft"
sys.path.insert(0, str(experiment))
import parallel_dependencies as parallel  # noqa: E402
import run_execution as execution  # noqa: E402

marker = execution.ARTIFACTS / "progress_recovery_20261017.json"
if marker.exists():
    raise RuntimeError("This approved recovery was already attempted; inspect its receipt")
plan = json.loads((execution.ARTIFACTS / "notebook_progress_recovery_plan.json").read_text())
targets = {"deps_saved_w1_002": 1, "deps_worker_002": 2}
api = KaggleApi()
api.authenticate()


def confirm_targets():
    metrics = json.loads((experiment / "metrics.json").read_text())
    for kind, old_version in targets.items():
        jobs = metrics["evidence"]["execution"]["jobs"][kind]
        latest = max(jobs.values(), key=lambda item: item["version"])
        if latest["version"] != old_version:
            raise RuntimeError("A newer version was already recorded: " + kind)
        request = ApiGetKernelRequest()
        request.user_name, request.kernel_slug = latest["kernel"].split("/", 1)
        with api.build_kaggle_client() as client:
            metadata = client.kernels.kernels_api_client.get_kernel(request).metadata
        if metadata.current_version_number != old_version:
            raise RuntimeError("The remote version changed: " + kind)
        if execution.kaggle_kernel_state(latest["kernel"]) != "CANCELED":
            raise RuntimeError("Cancellation is not confirmed: " + kind)


confirm_targets()
value = execution.config()
saved = plan["targets"]["deps_saved_w1_002"]
source_manifest = (
    execution.ARTIFACTS
    / "kaggle_outputs/deps_worker_001-v2/artifacts/task_dependencies/input_manifest.json"
)
if hashlib.sha256(source_manifest.read_bytes()).hexdigest() != saved["source_manifest_sha256"]:
    raise RuntimeError("The original worker001 checkpoint changed")
if execution.kaggle_kernel_state(saved["source_kernel"]) != "COMPLETE":
    raise RuntimeError("The original checkpoint is no longer published")
expected = plan["targets"]["deps_worker_002"]
if value["external_data"]["dependency_partitions"]["deps_worker_002"] != expected["partition"]:
    raise RuntimeError("The worker002 partition changed")
if (
    value["external_data"]["dependency_preparation_source_sha256"]
    != expected["preparation_source_sha256"]
):
    raise RuntimeError("The dependency preparation implementation changed")

heartbeat = json.loads((execution.ARTIFACTS / "execution_heartbeat.json").read_text())
pid = heartbeat["process_id"]
process_path = Path(f"/proc/{pid}")
if process_path.exists():
    arguments = (process_path / "cmdline").read_bytes().split(b"\0")
    if str(experiment / "run_execution.py").encode() not in arguments:
        raise RuntimeError("The controller PID belongs to a different process")
    os.kill(pid, signal.SIGTERM)
    deadline = time.monotonic() + 45
    while process_path.exists():
        if time.monotonic() >= deadline:
            raise RuntimeError("The old controller did not release execution")
        time.sleep(1)

with execution.execution_lock(execution.ARTIFACTS / "execution.lock"):
    confirm_targets()
    path = execution.ARTIFACTS / "dependency_parallel_state.json"
    state = json.loads(path.read_text())
    worker = state["workers"]["deps_worker_002"]
    if (
        worker["version"] != 2
        or worker["last_manifest_sha256"] != expected["saved_manifest_sha256"]
    ):
        raise RuntimeError("The saved worker002 state changed")
    receipt = {
        "at_utc": datetime.now(UTC).isoformat(),
        "user_approved_two_cancellations_and_one_retry_each": True,
        "user_confirmed_manual_cancellation": True,
        "remote_cancellation_acknowledged": targets,
        "old_controller_pid": pid,
        "retries": {},
    }
    execution.save(marker, receipt)
    for kind, old_version in targets.items():
        execution.record(
            {
                f"execution.jobs.{kind}.{old_version}.outcome": "failed",
                f"execution.jobs.{kind}.{old_version}.failure_reason": (
                    "CANCEL_ACKNOWLEDGED after user-authorized recovery of unobservable progress"
                ),
            }
        )
        receipt["attempting"] = kind
        execution.save(marker, receipt)
        metadata, version = execution.start_notebook(kind)
        if version != old_version + 1:
            raise RuntimeError("Unexpected retry version; inspect before continuing")
        receipt["retries"][kind] = {"version": version, "kernel": metadata["id"]}
        execution.save(marker, receipt)
        if kind == "deps_worker_002":
            worker.setdefault("superseded_versions", []).append(old_version)
            worker.update(metadata=metadata, version=version, phase="running")
            worker.pop("remote_status", None)
            parallel.save_state(state)
    receipt.pop("attempting")
    receipt["pushes_completed_at_utc"] = datetime.now(UTC).isoformat()
    execution.save(marker, receipt)
    execution.record(
        {
            "execution.progress_recovery_20261017": receipt,
            "execution.stop_reason": None,
            "execution.runner.state": "restarting",
        },
        status="running",
    )

subprocess.run(
    ["uv", "run", "python", str(experiment / "run_execution.py"), "--detach"],
    cwd=execution.ROOT,
    env=execution.ENV,
    check=True,
)
print(json.dumps(receipt, indent=2))
