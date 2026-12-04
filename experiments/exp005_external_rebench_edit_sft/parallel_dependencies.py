"""Dispatch disjoint dependency partitions on Kaggle; keep only metadata locally."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import signal
import subprocess
import time
from datetime import UTC, datetime

import run_execution as execution
from prepare_external_dependencies import partition_indices


def validate_partition_manifest(manifest, specification, previous, expected_order=None):
    proof = manifest.get("task_partition") or {}
    for name, expected in specification.items():
        if proof.get(name) != expected:
            raise ValueError("Dependency partition identity changed: " + name)
    _, start, stop, remaining = partition_indices(specification["total_issues"], specification)
    if "completed_ranges" in specification and proof.get("remaining_issues") != remaining:
        raise ValueError("Remaining dependency population changed")
    if (proof.get("start"), proof.get("stop")) != (start, stop):
        raise ValueError("Dependency partition boundaries changed")
    order = proof.get("ordered_task_ids_sha256", "")
    if len(order) != 64 or (expected_order and order != expected_order):
        raise ValueError("Workers selected different ordered tasks")
    processed = manifest["processed_issues"]
    if manifest["total_issues"] != stop - start or not 0 <= processed <= stop - start:
        raise ValueError("Invalid dependency partition coverage")
    if manifest["execution_finished"] and processed != stop - start:
        raise ValueError("An incomplete partition claimed completion")
    if processed <= previous and not manifest["execution_finished"]:
        raise RuntimeError("Dependency partition made no progress")
    return order


def state_summary(state):
    workers = state["workers"]
    return {
        "mode": "parallel_kaggle_cpu",
        "workers": workers,
        "processed_issues": max(
            state["legacy_processed_issues"],
            state.get("inherited_processed_issues", 0)
            + sum(worker["processed_issues"] for worker in workers.values()),
        ),
        "total_issues": state["total_issues"],
        "finished": all(worker["phase"] == "finished" for worker in workers.values())
        and state.get("repartition", {}).get("phase") != "draining",
        "ordered_task_ids_sha256": state.get("ordered_task_ids_sha256"),
        "inherited_processed_issues": state.get("inherited_processed_issues", 0),
        "repartition": state.get("repartition"),
    }


def save_state(state):
    execution.save(execution.ARTIFACTS / "dependency_parallel_state.json", state)
    execution.record({"execution.dependency_preparation": state_summary(state)})


def initial_state(value, evidence):
    partitions = value["external_data"]["dependency_partitions"]
    count = value["external_data"]["dependency_parallel_workers"]
    if len(partitions) != count or {p["index"] for p in partitions.values()} != set(range(count)):
        raise ValueError("The configured dependency partitions do not cover every worker")
    totals = {part["total_issues"] for part in partitions.values()}
    if len(totals) != 1 or any(part["count"] != count for part in partitions.values()):
        raise ValueError("Dependency workers disagree on the full task population")
    if evidence.get("finished"):
        raise ValueError("The complete legacy preparation does not need partition workers")
    return {
        "total_issues": totals.pop(),
        "legacy_processed_issues": evidence["processed_issues"],
        "workers": {
            kind: {
                "partition": specification,
                "phase": "idle",
                "processed_issues": 0,
                "consumed_versions": [],
            }
            for kind, specification in partitions.items()
        },
    }


def recover_or_start(kind, worker):
    metrics = json.loads((execution.EXPERIMENT / "metrics.json").read_text())
    jobs = metrics["evidence"]["execution"].get("jobs", {}).get(kind, {})
    excluded = set(worker["consumed_versions"]) | set(worker.get("superseded_versions", []))
    pending = [row for row in jobs.values() if row["version"] not in excluded]
    if pending:
        job = max(pending, key=lambda row: row["version"])
        if job.get("outcome") == "failed":
            raise RuntimeError(f"Repair failed {kind} v{job['version']} before restarting")
        execution.verify_remote_metadata(kind, job["metadata"], job["version"])
        return job["metadata"], job["version"]
    return execution.start_notebook(kind)


class LogReaders:
    """Owned local SSE readers; closing these never cancels Kaggle execution."""

    def __init__(self):
        self.processes = {}

    def path(self, kind, worker):
        return execution.ARTIFACTS / f"kaggle_{kind}_v{worker['version']}.log"

    def ensure(self, kind, worker):
        process = self.processes.get(kind)
        if process is not None and process.poll() is None:
            return
        with self.path(kind, worker).open("a") as stream:
            self.processes[kind] = subprocess.Popen(
                ["uv", "run", "kaggle", "kernels", "logs", "-f", worker["metadata"]["id"]],
                cwd=execution.ROOT,
                env=execution.ENV,
                stdin=subprocess.DEVNULL,
                stdout=stream,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )

    def stop(self, kind):
        process = self.processes.pop(kind, None)
        if process is None or process.poll() is not None:
            return
        try:
            os.killpg(process.pid, signal.SIGTERM)
            process.wait(timeout=10)
        except ProcessLookupError:
            pass
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait()

    def close(self):
        for kind in list(self.processes):
            self.stop(kind)


def read_part(kind, worker, state):
    output = (
        execution.finish_notebook(
            kind, worker["metadata"], worker["version"], terminal_confirmed=True
        )
        / "task_dependencies"
    )
    manifest = json.loads((output / "input_manifest.json").read_text())
    value = execution.config()
    if (
        manifest["preparation_source_sha256"]
        != value["external_data"]["dependency_preparation_source_sha256"]
    ):
        raise ValueError("Dependency installation implementation changed")
    order = validate_partition_manifest(
        manifest,
        worker["partition"],
        worker["processed_issues"],
        state.get("ordered_task_ids_sha256"),
    )
    return output, manifest, order


def consume_part(kind, worker, state, *, checkpoint=None):
    output, manifest, order = read_part(kind, worker, state)
    # No worker version is replaced until its immutable copy is fully verified.
    identifier = execution.preserve_dependency_part(
        output, worker["version"], source_kind=kind, completed_checkpoint=checkpoint
    )
    state["ordered_task_ids_sha256"] = order
    worker.update(
        processed_issues=manifest["processed_issues"],
        phase="finished" if manifest["execution_finished"] else "idle",
        last_saved_kernel=identifier,
        last_manifest_sha256=hashlib.sha256(
            (output / "input_manifest.json").read_bytes()
        ).hexdigest(),
    )
    worker["consumed_versions"].append(worker["version"])
    execution.save(
        execution.ARTIFACTS / "kaggle_metadata" / f"{kind}-v{worker['version']}-manifest.json",
        manifest,
    )
    save_state(state)
    shutil.rmtree(output.parent.parent)


def checkpoint_job(kind, worker):
    checkpoint = execution.dependency_checkpoint_kind(kind, worker["version"])
    metrics = json.loads((execution.EXPERIMENT / "metrics.json").read_text())
    jobs = metrics["evidence"]["execution"].get("jobs", {}).get(checkpoint, {})
    if not jobs:
        return None
    job = max(jobs.values(), key=lambda row: row["version"])
    return job


def start_checkpoint(kind, worker, state):
    output, _, _ = read_part(kind, worker, state)
    checkpoint, _ = execution.prepare_dependency_checkpoint(
        output, worker["version"], source_kind=kind
    )
    metadata, version = execution.start_notebook(checkpoint)
    return {"kind": checkpoint, "metadata": metadata, "version": version}


def advance_checkpoints(state, readers):
    """Poll every copy before starting more; one pending copy cannot block the others."""
    pending = []
    active_copies = 0
    for kind, worker in state["workers"].items():
        if worker["phase"] != "preserving":
            continue
        job = checkpoint_job(kind, worker)
        if job is None:
            pending.append((kind, worker))
            continue
        checkpoint = job["kind"]
        if job.get("outcome") == "failed":
            block_checkpoint(worker, state, job, readers, job.get("failure_reason", "failed"))
            continue
        remote = execution.kaggle_kernel_state(job["metadata"]["id"])
        if remote in {"ERROR", "CANCELED", "CANCELLED"}:
            execution.record(
                {
                    f"execution.jobs.{checkpoint}.{job['version']}.outcome": "failed",
                    f"execution.jobs.{checkpoint}.{job['version']}.failure_reason": remote,
                }
            )
            block_checkpoint(worker, state, job, readers, remote)
            continue
        if remote in {"COMPLETE", "COMPLETED"}:
            readers.stop(checkpoint)
            consume_part(kind, worker, state, checkpoint=job)
            dispatch_idle(state, readers)
        else:
            active_copies += 1
            readers.ensure(checkpoint, job)
    active_workers = sum(worker["phase"] == "running" for worker in state["workers"].values())
    limit = execution.config()["external_data"]["dependency_kaggle_cpu_slots"]
    for kind, worker in pending:
        if active_workers + active_copies >= limit:
            break
        job = start_checkpoint(kind, worker, state)
        readers.ensure(job["kind"], job)
        active_copies += 1


def block_checkpoint(worker, state, job, readers, reason):
    """Keep the source version intact while independent workers continue."""
    readers.stop(job["kind"])
    worker.update(
        phase="preservation_blocked",
        checkpoint_block={
            "kind": job["kind"],
            "version": job["version"],
            "source_version": worker["version"],
            "reason": reason,
            "at": datetime.now(UTC).isoformat(),
            "automatic_retry": False,
        },
    )
    save_state(state)


def dispatch_idle(state, readers):
    # Mutations are serial; the remote CPU jobs execute concurrently.
    for kind, worker in state["workers"].items():
        if worker["phase"] == "idle" and state.get("repartition", {}).get("phase") != "draining":
            limit = execution.config()["external_data"]["dependency_kaggle_cpu_slots"]
            occupied = sum(
                row["phase"] in {"running", "preserving"} for row in state["workers"].values()
            )
            if occupied >= limit:
                continue
            metadata, version = recover_or_start(kind, worker)
            worker.update(metadata=metadata, version=version, phase="running")
            save_state(state)
        if worker["phase"] == "running":
            readers.ensure(kind, worker)


def run_parallel_dependencies():
    from dependency_repartition import activate_if_ready, begin_drain, recover_commit

    recover_commit()
    path = execution.ARTIFACTS / "dependency_parallel_state.json"
    value = execution.config()
    if path.is_file():
        state = json.loads(path.read_text())
        actual = {kind: row["partition"] for kind, row in state["workers"].items()}
        if actual != value["external_data"]["dependency_partitions"]:
            raise ValueError("Cannot change partitions during dependency preparation")
    else:
        evidence = json.loads((execution.EXPERIMENT / "metrics.json").read_text())
        state = initial_state(value, evidence["evidence"]["execution"]["dependency_preparation"])
        save_state(state)
    readers = LogReaders()
    try:
        begin_drain(state)
        while not state_summary(state)["finished"]:
            dispatch_idle(state, readers)
            for kind, worker in state["workers"].items():
                if worker["phase"] in {"finished", "preserving", "preservation_blocked", "idle"}:
                    continue
                log = readers.path(kind, worker)
                text = log.read_text() if log.is_file() else ""
                # A completed cell can precede publication of attachable outputs.
                remote = execution.kaggle_kernel_state(worker["metadata"]["id"])
                if (
                    remote in {"ERROR", "CANCELED", "CANCELLED"}
                    or "PapermillExecutionError" in text
                ):
                    worker.update(phase="failed", remote_status=remote)
                    save_state(state)
                    raise RuntimeError(f"Kaggle {kind} v{worker['version']} failed; inspect {log}")
                if worker["phase"] == "failed":
                    raise RuntimeError(f"Repair failed {kind} before resuming")
                if remote in {
                    "COMPLETE",
                    "COMPLETED",
                }:
                    readers.stop(kind)
                    worker["phase"] = "preserving"
                    save_state(state)
            advance_checkpoints(state, readers)
            if activate_if_ready(state):
                dispatch_idle(state, readers)
            execution.save(
                execution.ARTIFACTS / "execution_heartbeat.json",
                {
                    "at": datetime.now(UTC).isoformat(),
                    "process_id": os.getpid(),
                    "stage": "parallel_kaggle_dependencies",
                    "repartition": state.get("repartition"),
                    "inherited_processed_issues": state.get("inherited_processed_issues", 0),
                    "workers": {
                        kind: {
                            key: row.get(key) for key in ("phase", "version", "processed_issues")
                        }
                        for kind, row in state["workers"].items()
                    },
                },
            )
            if not state_summary(state)["finished"]:
                time.sleep(value["runtime"]["kaggle_log_status_interval_seconds"])
    finally:
        readers.close()
    summary = state_summary(state)
    if summary["processed_issues"] != summary["total_issues"]:
        raise ValueError("Completed workers do not cover the full dependency population")
