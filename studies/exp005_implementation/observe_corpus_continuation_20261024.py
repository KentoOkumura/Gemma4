"""Observe exact continuation versions, bounded logs, and the local controller lock."""

# ruff: noqa: I001
import argparse
import fcntl
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from kaggle.api.kaggle_api_extended import KaggleApi

import run_corpus_continuation_20261024 as run
from retry_teacher_worker003_v4_20261023 import read_process
from data_pipeline import file_sha


def capture(item):
    kind, job = item
    path = run.ART / f"corpus_continuation_{kind}_v{job['version']}_20261024.log"
    code, stdout, stderr, expired = read_process(
        ["uv", "run", "kaggle", "kernels", "logs", "-f", job["kernel"]], 45
    )
    path.write_text(stdout)
    path.with_suffix(".stderr").write_text(stderr)
    events = []
    for line in stdout.splitlines():
        start = line.find("{")
        if start < 0:
            continue
        try:
            row = json.loads(line[start:])
        except ValueError:
            continue
        if row.get("stage") or row.get("event"):
            events.append(row)
    selected = [
        row
        for row in events
        if row.get("stage")
        in {
            "merge_inputs_start",
            "merged_corpus_verified",
            "corpus_partition_verified",
            "task_result",
        }
    ]
    return {
        "kind": kind,
        "version": job["version"],
        "path": str(path),
        "sha256": file_sha(path),
        "bytes": len(stdout.encode()),
        "reader_returncode": code,
        "reader_timed_out": expired,
        "last_events": events[-6:],
        "milestones": selected[-8:],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--logs", action="store_true")
    parser.add_argument("--finalize", action="store_true")
    args = parser.parse_args()
    state = json.loads(run.STATE.read_text())
    api = KaggleApi()
    api.authenticate()
    jobs = {kind: job for kind, job in state["jobs"].items() if "version" in job}
    before = {kind: run.observe(api, job) for kind, job in jobs.items()}
    logs = []
    if args.logs:
        with ThreadPoolExecutor(max_workers=5) as pool:
            logs = list(pool.map(capture, jobs.items()))
    after = {kind: run.observe(api, job) for kind, job in jobs.items()}
    metrics = json.loads((run.EXP / "metrics.json").read_text())["evidence"]["execution"]
    runner = metrics["runner"]
    proc = Path("/proc") / str(runner["process_id"])
    locked = {}
    for path in (run.LOCK, run.ART / "execution.lock"):
        with path.open("a+") as stream:
            try:
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                locked[str(path)] = True
            else:
                locked[str(path)] = False
                fcntl.flock(stream, fcntl.LOCK_UN)
    report = {
        "at_jst": run.chain.now(),
        "phase": state["phase"],
        "before": before,
        "after": after,
        "logs": logs,
        "runner": runner,
        "process_exists": proc.exists(),
        "locks": locked,
    }
    if proc.exists():
        report["command"] = (proc / "cmdline").read_bytes().replace(b"\0", b" ").decode()
        report["children"] = (proc / "task" / str(runner["process_id"]) / "children").read_text()
    path = run.ART / "corpus_continuation_observation_20261024.json"
    run.chain.repair.execution.save(path, report)
    if args.finalize:
        assert state["phase"] == "five_workers_started_controller_finished"
        assert all(
            row["status"]["status"] in {"RUNNING", "QUEUED", "PENDING", "COMPLETE"}
            for row in after.values()
        )
        assert len(jobs) == 6 and not proc.exists() and not any(locked.values())
        proof = jobs[run.KIND]["proof"]
        run.chain.repair.execution.record(
            {
                "execution.corpus_parallel.retained_processed_issues": proof["processed_issues"],
                "execution.corpus_parallel.retained_teacher_examples": proof["teacher_examples"],
                "execution.corpus_parallel.remaining_issues": proof["remaining_issues"],
                "execution.corpus_parallel.partition_counts": proof["worker_task_counts"],
                "execution.corpus_parallel.retained_count_added_once": True,
                "execution.corpus_parallel.manifest_sha256": proof["manifest_sha256"],
                "execution.corpus_parallel.partitions_sha256": proof["partitions_sha256"],
                "execution.corpus_parallel.verification_sha256": jobs[run.KIND][
                    "verification_sha256"
                ],
                "execution.corpus_parallel.continuation_verification_20261024": proof,
                "execution.corpus_parallel.continuation_observation_20261024": str(path),
            },
            status="running",
        )
    print(json.dumps(report, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
