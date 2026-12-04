"""Capture bounded monitoring evidence after the authorized w6 checkpoint retry."""
import hashlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

experiment = Path("experiments/exp005_external_rebench_edit_sft")
artifacts = experiment / "artifacts"
sys.path.insert(0, str(experiment.resolve()))
from notebook_progress import observe_progress  # noqa: E402

def read(path):
    return json.loads(path.read_text())

now = datetime.now(UTC)
metrics = read(experiment / "metrics.json")
execution = metrics["evidence"]["execution"]
parallel = read(artifacts / "dependency_parallel_state.json")
previous = read(artifacts / "notebook_progress_state.json")
latest_remote = read(Path("/tmp/exp005-monitor-20261018T1305-followup.json"))
jobs = []
for remote in latest_remote["jobs"]:
    kind = remote["kind"]
    worker = parallel["workers"][kind]
    assert worker["version"] == remote["version"]
    key = f"{kind}:v{worker['version']}"
    log = artifacts / f"kaggle_{kind}_v{worker['version']}.log"
    row = {
        **remote,
        "progress": observe_progress(
            log.read_text(errors="replace"),
            now=now,
            started_at=execution["jobs"][kind][str(worker["version"])]["at"],
            grace_seconds=600,
            previous=previous.get(key),
        ),
        "log_path": str(log.relative_to(experiment)),
        "log_mtime_utc": datetime.fromtimestamp(log.stat().st_mtime, UTC).isoformat(),
    }
    jobs.append(row)
worker = parallel["workers"]["deps_worker_006"]
preserved = read(artifacts / "kaggle_metadata/deps_worker_006-v11-preserved.json")
manifest_path = artifacts / "kaggle_metadata/deps_worker_006-v11-manifest.json"
manifest_sha = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
assert worker["version"] == 12 and 11 in worker["consumed_versions"]
assert worker["processed_issues"] == 464
assert "checkpoint_block" not in worker
assert preserved["manifest_sha256"] == manifest_sha == worker["last_manifest_sha256"]
assert execution["jobs"]["deps_saved_w6_011"]["3"]["outcome"] == "complete"
report = {
    "checked_at_utc": now.isoformat(),
    "remote_status_checked_at_utc": latest_remote["checked_at_utc"],
    "initial_observation": read(Path("/tmp/exp005-monitor-20261018T1305.json")),
    "jobs": jobs,
    "heartbeat": read(artifacts / "execution_heartbeat.json"),
    "execution_state": read(artifacts / "execution_state.json"),
    "os_lock_pid_observed": 15024,
    "controller_command_observed": "run_execution.py",
    "checkpoint_recovery": {
        "kind": "deps_saved_w6_011",
        "version": 3,
        "outcome": "complete",
        "verified_files": 1182,
        "manifest_sha256": manifest_sha,
        "source_version": 11,
        "source_cumulative_processed_issues": 464,
        "next_worker_version": 12,
        "next_worker_counter": next(j["progress"]["counter"] for j in jobs if j["kind"] == "deps_worker_006"),
        "preservation_hold_cleared": True,
        "prior_blank_log_root_cause": "unresolved",
    },
    "inherited_processed_issues": parallel["inherited_processed_issues"],
    "saved_processed_issues": parallel["inherited_processed_issues"] + sum(
        w["processed_issues"] for w in parallel["workers"].values()
    ),
    "observed_processed_lower_bound": parallel["inherited_processed_issues"] + sum(
        max(j["saved_processed_issues"], j["progress"]["counter"] or 0) for j in jobs
    ),
    "total_issues": parallel["total_issues"],
    "pushes_this_check": 0,
    "cancels_this_check": 0,
}
output = artifacts / "monitor_observation_20261018T1305.json"
output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
print(json.dumps({
    "artifact": str(output),
    "checked_at_utc": report["checked_at_utc"],
    "recovery": report["checkpoint_recovery"],
    "saved": report["saved_processed_issues"],
    "observed_lower_bound": report["observed_processed_lower_bound"],
    "jobs": [{k: j[k] for k in ("kind", "version", "remote_status", "progress")} for j in jobs],
}, ensure_ascii=False, indent=2))
