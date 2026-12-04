"""Read exact current versions and bounded logs without mutating Kaggle jobs."""

# ruff: noqa: I001
import fcntl
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import run_corpus_continuation_20261025 as run
from api_deadline import read_with_deadline
from data_pipeline import file_sha
from inspect_output_inventory import inspect
from retry_teacher_worker003_v4_20261023 import read_process

REPORT = run.ART / "worker001_v5_cancellation_20261025.json"


def capture(job):
    code, stdout, stderr, expired = read_process(
        ["uv", "run", "kaggle", "kernels", "logs", "-f", job["kernel"]], 45
    )
    path = run.ART / f"worker001_v5_review_{job['kind']}_v{job['version']}_20261025.log"
    path.write_text(stdout)
    path.with_suffix(".stderr").write_text(stderr)
    events = []
    for line in stdout.splitlines():
        try:
            event = json.loads(line[line.find("{") :])
        except ValueError:
            continue
        if isinstance(event, dict) and (event.get("stage") or event.get("event")):
            events.append(event)
    tasks = [event for event in events if event.get("stage") == "task_result"]
    assert len({event["instance_id"] for event in tasks}) == len(tasks)
    return {
        "path": str(path),
        "sha256": file_sha(path),
        "bytes": path.stat().st_size,
        "reader_returncode": code,
        "reader_timed_out": expired,
        "processed_in_log": len(tasks),
        "teacher_examples_in_log": sum(event.get("teacher_examples", 0) for event in tasks),
        "last_task_results": tasks[-5:],
        "last_events": events[-10:],
    }


def main():
    assert not REPORT.exists(), "Preserve the existing observation"
    state = json.loads(run.STATE.read_text())
    jobs = [
        {"kind": kind, "kernel": job["kernel"], "version": job["version"]}
        for kind, job in state["jobs"].items()
        if kind.startswith("data_worker_")
    ]
    assert [job["version"] for job in jobs] == [5, 4, 6, 5, 7]
    report = {"at_jst": run.chain.now(), "jobs": {}, "remote_mutations": False}
    for job in jobs:
        row = read_with_deadline(lambda job=job: inspect(job), 90)
        assert row["matches_latest_version"], row
        report["jobs"][job["kind"]] = {"before": row}
    run.chain.repair.execution.save(REPORT, report)
    with ThreadPoolExecutor(max_workers=5) as pool:
        logs = list(pool.map(capture, jobs))
    for job, log in zip(jobs, logs, strict=True):
        row = read_with_deadline(lambda job=job: inspect(job), 90)
        assert row["matches_latest_version"], row
        report["jobs"][job["kind"]].update(after=row, log=log)
    runner = json.loads((run.EXP / "metrics.json").read_text())["evidence"]["execution"]["runner"]
    proc = Path("/proc") / str(runner["process_id"])
    report["runner"] = {**runner, "process_exists": proc.exists()}
    report["locks"] = {}
    for path in (run.LOCK, run.chain.LOCK, run.ART / "execution.lock"):
        with path.open("a+") as stream:
            try:
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                report["locks"][str(path)] = True
            else:
                report["locks"][str(path)] = False
                fcntl.flock(stream, fcntl.LOCK_UN)
    report["finished_at_jst"] = run.chain.now()
    run.chain.repair.execution.save(REPORT, report)
    print(json.dumps(report, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
