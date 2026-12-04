"""Retry the three other copies the user manually stopped, exactly once each."""

import argparse
import hashlib
import json
import subprocess
from datetime import UTC, datetime

from kaggle.api.kaggle_api_extended import KaggleApi
from retry_w1_009_checkpoint import confirm_remote, execution, experiment

TARGETS = {
    "deps_saved_w3_011": ("deps_worker_003", 11),
    "deps_saved_w5_006": ("deps_worker_005", 6),
    "deps_saved_w6_005": ("deps_worker_006", 5),
}
MARKER = execution.ARTIFACTS / "checkpoint_retry_others_20261018.json"


def preflight():
    if MARKER.exists():
        raise RuntimeError("This retry batch was already attempted; inspect the receipt")
    metrics = json.loads((experiment / "metrics.json").read_text())
    state = json.loads((execution.ARTIFACTS / "dependency_parallel_state.json").read_text())
    value = execution.config()
    api = KaggleApi()
    api.authenticate()
    targets = {}
    for kind, (source_kind, source_version) in TARGETS.items():
        latest = max(
            metrics["evidence"]["execution"]["jobs"][kind].values(), key=lambda row: row["version"]
        )
        if latest["version"] != 1:
            raise RuntimeError("A replacement version already exists: " + kind)
        worker = state["workers"][source_kind]
        if worker["version"] != source_version or worker["phase"] != "preserving":
            raise RuntimeError("Original worker no longer awaits this copy: " + kind)
        source = "kentookumura/exp005-external-rebench-edit-sft-" + source_kind.replace("_", "-")
        spec = value["external_data"]["checkpoint_copies"][kind]
        if spec["source_kernel"] != source:
            raise RuntimeError("Unexpected source kernel")
        if value["runtime"]["kaggle"][kind]["kernel_sources"] != [source]:
            raise RuntimeError("The retry must attach its original worker output")
        path = execution.ARTIFACTS / (
            f"kaggle_outputs/{source_kind}-v{source_version}/artifacts/task_dependencies/"
            "input_manifest.json"
        )
        content = path.read_bytes()
        sha = hashlib.sha256(content).hexdigest()
        if sha != spec["manifest_sha256"]:
            raise RuntimeError("Original manifest changed: " + kind)
        cancelled = confirm_remote(
            api, latest["kernel"], 1, {"CANCEL_ACKNOWLEDGED", "CANCELED", "CANCELLED"}
        )
        completed = confirm_remote(api, source, source_version, {"COMPLETE", "COMPLETED"})
        targets[kind] = {
            "old_version": 1,
            "old_version_status": cancelled,
            "source_kernel": source,
            "source_version": source_version,
            "source_status": completed,
            "manifest_sha256": sha,
            "source_processed_issues": json.loads(content)["processed_issues"],
        }
    return {
        "at_utc": datetime.now(UTC).isoformat(),
        "authorization": "Following the w1 retry request, user confirmed stopping the other copies",
        "targets": targets,
        "retries": {},
        "retry_limit_per_target": 1,
        "remote_cancellations_sent": 0,
        "worker_replays": 0,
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
        execution.save(MARKER, receipt)
        for kind in TARGETS:
            execution.record(
                {
                    f"execution.jobs.{kind}.1.outcome": "failed",
                    f"execution.jobs.{kind}.1.failure_reason": "Cancelled by user",
                }
            )
            receipt["attempting"] = kind
            execution.save(MARKER, receipt)
            metadata, version = execution.start_notebook(kind)
            receipt["retries"][kind] = {
                "version": version,
                "kernel": metadata["id"],
                "remote_input_metadata_verified": True,
                "pushed_at_utc": datetime.now(UTC).isoformat(),
            }
            execution.save(MARKER, receipt)
            if version != 2:
                raise RuntimeError("Unexpected replacement version; inspect before continuing")
            execution.record({f"execution.jobs.{kind}.1.superseded_by_version": version})
        receipt.pop("attempting")
        receipt["pushes_completed_at_utc"] = datetime.now(UTC).isoformat()
        execution.save(MARKER, receipt)
        execution.record(
            {
                "execution.checkpoint_retry_others_20261018": receipt,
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


if __name__ == "__main__":
    main()
