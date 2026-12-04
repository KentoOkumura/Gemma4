"""Finish immutable input consolidation, then launch the authorized data Notebook once."""

from __future__ import annotations

import argparse
import json
import os
import signal
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path

import run_execution as execution
from consolidate_dependencies import attach_consolidated, digest, verify_group
from kaggle_outputs import ArtifactsNotReady, download_artifacts
from parallel_dependencies import LogReaders

STATE = execution.ARTIFACTS / "teacher_preparation_state.json"


def persist(state):
    state["at"] = datetime.now(UTC).isoformat()
    execution.save(STATE, state)
    execution.save(
        execution.ARTIFACTS / "execution_heartbeat.json",
        {
            "at": state["at"],
            "process_id": os.getpid(),
            "stage": state["phase"],
            "verified_groups": sum(j["phase"] == "verified" for j in state["jobs"].values()),
            "total_groups": len(state["jobs"]),
        },
    )


def start_once(kind, job, state):
    metrics = json.loads((execution.EXPERIMENT / "metrics.json").read_text())
    history = metrics["evidence"]["execution"].get("jobs", {}).get(kind, {})
    authorized_after = job.get("authorized_retry_after_version", 0)
    history = {key: row for key, row in history.items() if row["version"] > authorized_after}
    if history:
        row = max(history.values(), key=lambda r: r["version"])
        if row.get("outcome") == "failed":
            raise RuntimeError("Additional retry push requires review: " + kind)
        metadata, version = row["metadata"], row["version"]
        execution.verify_remote_metadata(kind, metadata, version)
    else:
        if job["phase"] != "pending":
            raise RuntimeError(
                "Uncertain previous dispatch; inspect remote state before retrying: " + kind
            )
        job["phase"] = "dispatching"
        persist(state)
        metadata, version = execution.start_notebook(kind)
    job.update(phase="running", metadata=metadata, version=version)
    persist(state)


def main():
    value = execution.config()
    plan = value["external_data"]["dependency_consolidation"]
    if plan["plan_sha256"] != digest({k: v for k, v in plan.items() if k != "plan_sha256"}):
        raise ValueError("Consolidation plan changed")
    state = (
        json.loads(STATE.read_text())
        if STATE.exists()
        else {
            "plan_sha256": plan["plan_sha256"],
            "phase": "consolidating_dependencies",
            "jobs": {g["kind"]: {"phase": "pending"} for g in plan["groups"]},
            "data": {"phase": "pending"},
        }
    )
    if state["plan_sha256"] != plan["plan_sha256"]:
        raise ValueError("Cannot replace an active consolidation plan")
    if state.get("data", {}).get("phase") in {"failed", "blocked"}:
        raise RuntimeError("Additional retry push requires review: data")
    if any(job["phase"] == "failed" for job in state["jobs"].values()):
        raise RuntimeError("Review the failed consolidation before resuming")
    readers = LogReaders()
    execution.record(
        {
            "execution.runner": {
                "process_id": os.getpid(),
                "state": "running",
                "entrypoint": "run_teacher_preparation.py",
            },
            "execution.teacher_preparation": {
                **json.loads((execution.EXPERIMENT / "metrics.json").read_text())["evidence"][
                    "execution"
                ].get("teacher_preparation", {}),
                "plan": str(execution.ARTIFACTS / "dependency_consolidation_plan.json"),
                "state": str(STATE),
            },
        },
        status="running",
    )
    try:
        while any(j["phase"] not in {"verified", "blocked"} for j in state["jobs"].values()):
            active = sum(j["phase"] in {"running", "dispatching"} for j in state["jobs"].values())
            for group in plan["groups"]:
                kind, job = group["kind"], state["jobs"][group["kind"]]
                if job["phase"] == "dispatching" or (
                    job["phase"] == "pending"
                    and active < value["external_data"]["dependency_kaggle_cpu_slots"]
                ):
                    was_pending = job["phase"] == "pending"
                    start_once(kind, job, state)
                    active += was_pending
                if job["phase"] != "running":
                    continue
                readers.ensure(kind, job)
                remote = execution.kaggle_kernel_state(job["metadata"]["id"])
                log = readers.path(kind, job)
                text = log.read_text(errors="replace") if log.exists() else ""
                if (
                    remote in {"ERROR", "CANCELED", "CANCELLED"}
                    or "PapermillExecutionError" in text
                ):
                    job.update(phase="failed", remote_status=remote)
                    persist(state)
                    raise RuntimeError(
                        f"Consolidation {kind} v{job['version']} failed; no automatic retry"
                    )
                if remote not in {"COMPLETE", "COMPLETED"}:
                    continue
                output = execution.ARTIFACTS / "kaggle_outputs" / f"{kind}-v{job['version']}"
                selected = [
                    "artifacts/checkpoint/input_manifest.json",
                    "artifacts/checkpoint/verification.json",
                ]
                try:
                    download_artifacts(
                        job["metadata"]["id"],
                        output,
                        required_files=selected,
                        selected_files=selected,
                        listing_policy=value["runtime"]["kaggle_output_listing"],
                        version=job["version"],
                    )
                except ArtifactsNotReady:
                    continue
                sha = verify_group(plan, group, output / "artifacts/checkpoint")
                job.update(phase="verified", manifest_sha256=sha, output=str(output))
                execution.record(
                    {
                        f"execution.jobs.{kind}.{job['version']}.outcome": "complete",
                        f"execution.jobs.{kind}.{job['version']}.verification_manifest_sha256": sha,
                    }
                )
                persist(state)
                readers.stop(kind)
                active -= 1
            persist(state)
            if any(j["phase"] not in {"verified", "blocked"} for j in state["jobs"].values()):
                time.sleep(value["runtime"]["kaggle_log_status_interval_seconds"])
        if any(j["phase"] == "blocked" for j in state["jobs"].values()):
            state["phase"] = "awaiting_retry_approval"
            persist(state)
            execution.record({"execution.runner.state": "awaiting_retry_approval"})
            return
        # Re-read all verification files before changing the authoritative inputs.
        for group in plan["groups"]:
            job = state["jobs"][group["kind"]]
            verify_group(plan, group, Path(job["output"]) / "artifacts/checkpoint")
        value = attach_consolidated(execution.config(), plan, state["jobs"])
        execution.write_config(value)
        state["phase"] = "dependency_consolidation_verified"
        persist(state)
        execution.record(
            {
                "execution.dependency_consolidation": {
                    "groups": len(plan["groups"]),
                    "parts": len(plan["source_parts"]),
                    "processed_issues": plan["processed_issues"],
                    "plan_sha256": plan["plan_sha256"],
                    "all_files_verified": True,
                }
            }
        )
        if state["data"]["phase"] in {"pending", "dispatching"}:
            start_once("data", state["data"], state)
        state["phase"] = "teacher_notebook_started"
        persist(state)
        execution.record(
            {
                "execution.teacher_preparation.data": state["data"],
                "execution.runner.state": "teacher_started_controller_finished",
            }
        )
    finally:
        readers.close()


def execute():
    with execution.execution_lock(execution.ARTIFACTS / "execution.lock"):
        try:
            main()
        except Exception as error:
            execution.event("execution_stopped", error=str(error))
            execution.record(
                {"execution.stop_reason": str(error), "execution.runner.state": "stopped"},
                status="failed",
            )
            raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--detach", action="store_true")
    args = parser.parse_args()
    if args.detach:
        with (execution.ARTIFACTS / "teacher_preparation.log").open("a") as stream:
            child = subprocess.Popen(
                ["uv", "run", "python", str(Path(__file__).resolve())],
                cwd=execution.ROOT,
                env=execution.ENV,
                stdin=subprocess.DEVNULL,
                stdout=stream,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
        print(json.dumps({"process_id": child.pid, "state": str(STATE)}))
    else:
        signal.signal(signal.SIGTERM, execution.interrupted)
        signal.signal(signal.SIGINT, execution.interrupted)
        execute()
