"""One user-requested retry of the manually cancelled w3_013 copy.

No remote cancellation or worker replay. Refuse duplicate push attempts and
require the normal controller's OS lock before starting the replacement copy.
"""

import argparse
import hashlib
import json
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

from kaggle.api.kaggle_api_extended import KaggleApi
from kagglesdk.kernels.types.kernels_api_service import (
    ApiGetKernelRequest,
    ApiGetKernelSessionStatusRequest,
    ApiListKernelSessionOutputRequest,
)

experiment = Path(__file__).resolve().parents[2] / "experiments/exp005_external_rebench_edit_sft"
sys.path.insert(0, str(experiment))
import run_execution as execution  # noqa: E402

KIND = "deps_saved_w3_013"
SOURCE_KIND = "deps_worker_003"
SOURCE = "kentookumura/exp005-external-rebench-edit-sft-deps-worker-003"
MARKER = execution.ARTIFACTS / "checkpoint_retry_w3_013_20261018.json"


def confirm_remote(api, kernel, version, accepted):
    owner, slug = kernel.split("/")
    with api.build_kaggle_client() as client:
        request = ApiGetKernelRequest()
        request.user_name, request.kernel_slug = owner, slug
        metadata = client.kernels.kernels_api_client.get_kernel(request).metadata.to_dict()
        if metadata["currentVersionNumber"] != version:
            raise RuntimeError("Remote version changed; refusing a duplicate or stale retry")
        request = ApiGetKernelSessionStatusRequest()
        request.user_name, request.kernel_slug = owner, slug
        request.version_label = f"v{version}"
        status = client.kernels.kernels_api_client.get_kernel_session_status(request).to_dict()
        if status["status"] not in accepted:
            raise RuntimeError("Remote state changed: " + str(status))
        return status


def preflight():
    if MARKER.exists():
        raise RuntimeError("Retry was already attempted; inspect its receipt before doing anything")
    metrics = json.loads((experiment / "metrics.json").read_text())
    latest = max(
        metrics["evidence"]["execution"]["jobs"][KIND].values(), key=lambda row: row["version"]
    )
    if latest["version"] != 1:
        raise RuntimeError("Expected the user-stopped v1")
    state = json.loads((execution.ARTIFACTS / "dependency_parallel_state.json").read_text())
    worker = state["workers"][SOURCE_KIND]
    if worker["version"] != 13 or worker["phase"] != "preserving":
        raise RuntimeError("Original worker is no longer awaiting this copy")
    value = execution.config()
    specification = value["external_data"]["checkpoint_copies"][KIND]
    if specification["source_kernel"] != SOURCE:
        raise RuntimeError("Unexpected source kernel")
    if value["runtime"]["kaggle"][KIND]["kernel_sources"] != [SOURCE]:
        raise RuntimeError("The retry must attach the original worker output")
    manifest_path = execution.ARTIFACTS / (
        "kaggle_outputs/deps_worker_003-v13/artifacts/task_dependencies/input_manifest.json"
    )
    content = manifest_path.read_bytes()
    sha = hashlib.sha256(content).hexdigest()
    if sha != specification["manifest_sha256"]:
        raise RuntimeError("Original manifest identity changed")
    if json.loads(content)["processed_issues"] != 278:
        raise RuntimeError("Unexpected saved progress")
    api = KaggleApi()
    api.authenticate()
    cancelled = confirm_remote(
        api, latest["kernel"], 1, {"CANCEL_ACKNOWLEDGED", "CANCELED", "CANCELLED"}
    )
    source_status = confirm_remote(api, SOURCE, 13, {"COMPLETE", "COMPLETED"})
    with api.build_kaggle_client() as client:
        request = ApiListKernelSessionOutputRequest()
        request.user_name, request.kernel_slug = latest["kernel"].split("/")
        request.version_label = "v1"
        request.page_size = 1
        output = client.kernels.kernels_api_client.list_kernel_session_output(request)
        if output.files or output.next_page_token:
            raise RuntimeError("Cancelled copy has published files; inspect before retrying")
    return {
        "at_utc": datetime.now(UTC).isoformat(),
        "authorization": (
            "User confirmed deps_saved_w3_013 v1 stopped; continue the authorized repair/retry"
        ),
        "kind": KIND,
        "old_version": 1,
        "old_version_status": cancelled,
        "source_kernel": SOURCE,
        "source_version": 13,
        "source_status": source_status,
        "source_manifest_sha256": sha,
        "source_processed_issues": json.loads(content)["processed_issues"],
        "remote_cancellations_sent": 0,
        "worker_replays": 0,
        "retry_limit": 1,
        "retry_attempted": False,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    receipt = preflight()
    if not args.execute:
        print(json.dumps(receipt, indent=2))
        return
    with execution.execution_lock(execution.ARTIFACTS / "execution.lock"):
        receipt = preflight()
        receipt["retry_attempted"] = True
        execution.save(MARKER, receipt)
        state_path = execution.ARTIFACTS / "dependency_parallel_state.json"
        state_before = json.loads(state_path.read_text())
        execution.record(
            {
                "execution.jobs.deps_saved_w3_013.1.outcome": "failed",
                "execution.jobs.deps_saved_w3_013.1.failure_reason": "Cancelled by user",
            }
        )
        metadata, version = execution.start_notebook(KIND)
        if json.loads(state_path.read_text()) != state_before:
            raise RuntimeError("Worker state changed during copy-only retry")
        receipt.update(
            worker_state_unchanged=True,
            retry_version=version,
            kernel=metadata["id"],
            remote_input_metadata_verified=True,
            pushed_at_utc=datetime.now(UTC).isoformat(),
        )
        execution.save(MARKER, receipt)
        if version != 2:
            raise RuntimeError("Unexpected replacement version; inspect before resuming")
        execution.record(
            {
                "execution.checkpoint_retry_w3_013_20261018": receipt,
                "execution.progress_notifications.deps_saved_w3_013_v1.state": (
                    "cancelled_by_user_replaced_with_v2"
                ),
                "execution.stop_reason": None,
                "execution.runner.state": "restarting",
                "execution.jobs.deps_saved_w3_013.1.superseded_by_version": version,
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


if __name__ == "__main__":
    main()
