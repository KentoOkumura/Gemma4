"""Observe session status and log counters without changing Kaggle jobs."""

import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

import yaml
from kaggle.api.kaggle_api_extended import KaggleApi

experiment = Path(__file__).resolve().parents[2] / "experiments/exp005_external_rebench_edit_sft"
artifacts = experiment / "artifacts"
sys.path.insert(0, str(experiment))
from notebook_progress import observe_progress  # noqa: E402

policy = yaml.safe_load((experiment / "config.yaml").read_text())["runtime"]
progress_path = artifacts / "notebook_progress_state.json"
previous_progress = json.loads(progress_path.read_text()) if progress_path.exists() else {}
state = json.loads((artifacts / "execution_state.json").read_text())
heartbeat = json.loads((artifacts / "execution_heartbeat.json").read_text())
parallel = json.loads((artifacts / "dependency_parallel_state.json").read_text())
metrics = json.loads((experiment / "metrics.json").read_text())
jobs = [
    {
        "kind": kind,
        "kernel": row["metadata"]["id"],
        "version": row["version"],
        "controller_phase": row["phase"],
        "saved_processed_issues": row["processed_issues"],
    }
    for kind, row in parallel["workers"].items()
    if row.get("metadata") and row.get("version") is not None
]
if state.get("kernel") and state["kernel"] not in {job["kernel"] for job in jobs}:
    jobs.append({key: state[key] for key in ("kind", "kernel", "version")})
for kind, versions in metrics["evidence"]["execution"].get("jobs", {}).items():
    if not kind.startswith("deps_saved_") or not versions:
        continue
    latest = max(versions.values(), key=lambda row: row["version"])
    if latest.get("outcome") == "complete" or latest["kernel"] in {job["kernel"] for job in jobs}:
        continue
    jobs.append(
        {
            **{key: latest[key] for key in ("kind", "kernel", "version")},
            "recorded_outcome": latest.get("outcome", "pending"),
        }
    )


def remote(job):
    api = KaggleApi()
    api.authenticate()
    try:
        status = str(api.kernels_status(job["kernel"]).status).upper().rsplit(".", 1)[-1]
    except Exception as error:
        status = type(error).__name__
    return {**job, "remote_status": status}


try:
    os.kill(heartbeat["process_id"], 0)
    alive = True
except ProcessLookupError:
    alive = False
now = datetime.now(UTC)
with ThreadPoolExecutor(max_workers=4) as pool:
    result = list(pool.map(remote, jobs))
progress_state = {}
for job in result:
    key = f"{job['kind']}:v{job['version']}"
    recorded = (
        metrics["evidence"]["execution"]
        .get("jobs", {})
        .get(job["kind"], {})
        .get(str(job["version"]), {})
    )
    log = artifacts / f"kaggle_{job['kind']}_v{job['version']}.log"
    progress = observe_progress(
        log.read_text(errors="replace") if log.exists() else "",
        now=now,
        started_at=recorded.get("at"),
        grace_seconds=policy["kaggle_progress_warning_seconds"],
        previous=previous_progress.get(key),
    )
    if job["remote_status"] in {"COMPLETE", "COMPLETED"} or job.get("controller_phase") == "idle":
        progress["attention_required"] = False
    job["progress"] = progress
    progress_state[key] = progress
temporary = progress_path.with_suffix(".tmp")
temporary.write_text(json.dumps(progress_state, ensure_ascii=False, indent=2) + "\n")
temporary.replace(progress_path)
print(
    json.dumps(
        {
            "checked_at_utc": now.isoformat(),
            "controller_alive": alive,
            "process_id": heartbeat["process_id"],
            "heartbeat_age_seconds": (
                now - datetime.fromisoformat(heartbeat["at"])
            ).total_seconds(),
            "controller_stage": state["stage"],
            "heartbeat_stage": heartbeat["stage"],
            "repartition": parallel.get("repartition"),
            "inherited_processed_issues": parallel.get("inherited_processed_issues", 0),
            "awaiting_initial_dispatch": [
                kind for kind, worker in parallel["workers"].items() if not worker.get("metadata")
            ],
            "progress_attention_required": any(
                job["progress"]["attention_required"] for job in result
            ),
            "jobs": result,
        },
        ensure_ascii=False,
        indent=2,
    )
)
