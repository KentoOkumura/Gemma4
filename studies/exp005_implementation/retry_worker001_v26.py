"""Retry the user-stopped worker001 once, keeping its verified saved prefix."""

import argparse
import copy
import hashlib
import json
import subprocess
import sys
from datetime import UTC, datetime

from kaggle.api.kaggle_api_extended import KaggleApi
from kagglesdk.kernels.types.kernels_api_service import ApiListKernelSessionOutputRequest
from retry_w1_009_checkpoint import confirm_remote, execution, experiment

sys.path.insert(0, str(experiment))
import parallel_dependencies as parallel  # noqa: E402
import worker_inputs  # noqa: E402

KIND = "deps_worker_001"
MARKER = execution.ARTIFACTS / "worker001_v26_retry_20261019.json"


def preflight():
    if MARKER.exists():
        raise RuntimeError("This retry was already attempted; inspect its receipt")
    path = execution.ARTIFACTS / "dependency_parallel_state.json"
    state = json.loads(path.read_text())
    worker = state["workers"][KIND]
    if worker["version"] != 26 or worker["processed_issues"] != 821:
        raise RuntimeError("Worker identity or saved progress changed")
    if worker["phase"] != "failed":
        raise RuntimeError("Wait for the controller to record this cancelled worker as failed")
    metrics = json.loads((experiment / "metrics.json").read_text())
    latest = max(
        metrics["evidence"]["execution"]["jobs"][KIND].values(), key=lambda job: job["version"]
    )
    if latest["version"] != 26:
        raise RuntimeError("A newer job was already recorded")
    value = execution.config()
    plan = worker_inputs.build_worker_input_plan(
        value, KIND, worker, execution.ARTIFACTS / "kaggle_metadata"
    )
    assert plan["verified_receipt_count"] == 821
    saved = json.loads(
        (execution.ARTIFACTS / "kaggle_metadata/deps_worker_001-v25-preserved.json").read_text()
    )
    manifest = (
        execution.ARTIFACTS / "kaggle_metadata/deps_worker_001-v25-manifest.json"
    ).read_bytes()
    if saved["manifest_sha256"] != hashlib.sha256(manifest).hexdigest():
        raise RuntimeError("Saved checkpoint manifest changed")
    if worker["last_saved_kernel"] != saved["kernel"] or 25 not in worker["consumed_versions"]:
        raise RuntimeError("Latest checkpoint was not verified and consumed")
    api = KaggleApi()
    api.authenticate()
    cancelled = confirm_remote(
        api, worker["metadata"]["id"], 26, {"CANCEL_ACKNOWLEDGED", "CANCELED", "CANCELLED"}
    )
    source_status = confirm_remote(api, saved["kernel"], 1, {"COMPLETE", "COMPLETED"})
    with api.build_kaggle_client() as client:
        request = ApiListKernelSessionOutputRequest()
        request.user_name, request.kernel_slug = worker["metadata"]["id"].split("/")
        request.version_label = "v26"
        request.page_size = 1
        output = client.kernels.kernels_api_client.list_kernel_session_output(request)
        if output.files or output.next_page_token:
            raise RuntimeError("Cancelled version has published files; inspect before replacing it")
    report = {
        "prepared_at_utc": datetime.now(UTC).isoformat(),
        "authorization": (
            "User confirmed worker001 v26 stopped; continue the authorized repair/retry"
        ),
        "kind": KIND,
        "cancelled_version": 26,
        "cancelled_status": cancelled,
        "cancelled_version_published_file_count": 0,
        "saved_kernel": saved["kernel"],
        "saved_kernel_version": 1,
        "saved_status": source_status,
        "saved_manifest_sha256": saved["manifest_sha256"],
        "resume_processed_issues": 821,
        "verified_receipt_count": plan["verified_receipt_count"],
        "resume_parts": len(plan["dependency_dirs"]),
        "partition": plan["partition"],
        "remote_cancellations_sent": 0,
        "retry_limit": 1,
    }
    return state, report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    if not args.execute:
        _, report = preflight()
        print(json.dumps(report, indent=2))
        return
    with execution.execution_lock(execution.ARTIFACTS / "execution.lock"):
        state, report = preflight()
        others = {
            kind: copy.deepcopy(row) for kind, row in state["workers"].items() if kind != KIND
        }
        worker = state["workers"][KIND]
        report["phase"] = "retry_attempt_started"
        execution.save(MARKER, report)
        execution.record(
            {
                "execution.jobs.deps_worker_001.26.outcome": "failed",
                "execution.jobs.deps_worker_001.26.failure_reason": (
                    "Cancelled by user; no published output"
                ),
            }
        )
        worker["superseded_versions"] = sorted(set(worker.get("superseded_versions", [])) | {26})
        worker["phase"] = "idle"
        worker.pop("remote_status", None)
        parallel.save_state(state)
        metadata, version = parallel.recover_or_start(KIND, worker)
        if version != 27:
            raise RuntimeError("Unexpected new version; inspect before continuing")
        worker.update(metadata=metadata, version=version, phase="running")
        assert all(state["workers"][kind] == row for kind, row in others.items())
        parallel.save_state(state)
        report.update(
            phase="pushed_metadata_verified",
            retry_version=version,
            pushed_at_utc=datetime.now(UTC).isoformat(),
            other_four_state_unchanged=True,
            metadata=metadata,
        )
        execution.save(MARKER, report)
        execution.record(
            {
                "execution.worker001_v26_retry_20261019": report,
                "execution.jobs.deps_worker_001.26.superseded_by_version": version,
                "execution.progress_notifications.deps_worker_001_v26.state": (
                    "cancelled_by_user_replaced_with_v27"
                ),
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
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
