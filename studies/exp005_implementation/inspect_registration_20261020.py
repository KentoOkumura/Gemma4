"""Read bounded evidence while the existing Dataset registration runs."""

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXPERIMENT = ROOT / "experiments/exp005_external_rebench_edit_sft"
ARTIFACTS = EXPERIMENT / "artifacts"


def read_json(path):
    return json.loads(path.read_text()) if path.exists() else None


def bounded(value):
    if isinstance(value, str) and len(value) > 2000:
        return {"characters": len(value), "tail": value[-2000:]}
    if isinstance(value, dict):
        return {key: bounded(item) for key, item in value.items()}
    if isinstance(value, list):
        return [bounded(item) for item in value]
    return value


def process(pid):
    base = Path(f"/proc/{pid}")
    try:
        command = (base / "cmdline").read_bytes().replace(b"\0", b" ").decode()
        status = (base / "status").read_text()
        children = (base / "task" / str(pid) / "children").read_text().split()
        return {
            "pid": pid,
            "command": command,
            "status": [line for line in status.splitlines() if line.startswith(("State:", "PPid:"))],
            "io": (base / "io").read_text(),
            "children": [int(child) for child in children],
        }
    except FileNotFoundError:
        return {"pid": pid, "exists": False}


def main():
    metrics = read_json(EXPERIMENT / "metrics.json")
    execution = metrics["evidence"]["execution"]
    parallel = read_json(ARTIFACTS / "dependency_parallel_state.json")
    pid = execution["runner"]["process_id"]
    processes = [process(pid)]
    for parent in list(processes):
        for child in parent.get("children", []):
            processes.append(process(child))
    for parent in list(processes)[1:]:
        for child in parent.get("children", []):
            processes.append(process(child))
    inode = (ARTIFACTS / "execution.lock").stat().st_ino
    workers = {}
    for kind, worker in parallel["workers"].items():
        version = worker["version"]
        manifest_path = ARTIFACTS / "kaggle_metadata" / f"{kind}-v{version}-manifest.json"
        receipt_path = ARTIFACTS / "kaggle_metadata" / f"{kind}-v{version}-preserved.json"
        receipt = read_json(receipt_path)
        workers[kind] = {
            "version": version,
            "phase": worker["phase"],
            "processed_issues": worker["processed_issues"],
            "checkpoint_block": worker.get("checkpoint_block"),
            "manifest_sha256": hashlib.sha256(manifest_path.read_bytes()).hexdigest()
            if manifest_path.exists() else None,
            "preservation_receipt": receipt,
        }
    report = {
        "observed_at_utc": datetime.now(UTC).isoformat(),
        "metrics_status": metrics["status"],
        "runner": execution.get("runner"),
        "stop_reason": bounded(execution.get("stop_reason")),
        "execution_state": bounded(read_json(ARTIFACTS / "execution_state.json")),
        "heartbeat": read_json(ARTIFACTS / "execution_heartbeat.json"),
        "processes": processes,
        "lock_inode": inode,
        "lock_owners": [line for line in Path("/proc/locks").read_text().splitlines() if f":{inode} " in line],
        "recovery": read_json(ARTIFACTS / "dataset_registration_recovery_20261020.json"),
        "dataset_receipt": read_json(ARTIFACTS / "kaggle_metadata/dataset-exp005-training-wheels.json"),
        "dependency_finished": execution.get("dependency_preparation", {}).get("finished"),
        "workers": workers,
        "inherited_processed_issues": parallel.get("inherited_processed_issues", 0),
        "saved_processed_issues": parallel.get("inherited_processed_issues", 0)
        + sum(worker["processed_issues"] for worker in parallel["workers"].values()),
        "notebook_progress": read_json(ARTIFACTS / "notebook_progress_state.json"),
        "latest_non_dependency_jobs": {
            kind: max(versions.values(), key=lambda job: job["version"])
            for kind, versions in execution.get("jobs", {}).items()
            if not kind.startswith("deps_") and versions
        },
    }
    path = ARTIFACTS / "monitor_observation_20261019T1649.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
