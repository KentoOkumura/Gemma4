"""Read latest teacher-worker versions, bounded manifests and logs; no dispatch."""

# chain initializes the experiment module path.
# ruff: noqa: I001
import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from kaggle.api.kaggle_api_extended import KaggleApi

import run_corpus_parallel_20261023 as chain
from api_deadline import read_with_deadline
from data_pipeline import file_sha
from inspect_output_inventory import inspect
from retry_teacher_worker003_v4_20261023 import read_process

ART = chain.ART
REPORT = ART / "teacher_workers_end_observation_20261024.json"
DEST = ART / "teacher_workers_end_20261024"


def log_read(item):
    kind, row = item
    code, text, stderr, timeout = read_process(
        ["uv", "run", "kaggle", "kernels", "logs", "-f", row["kernel"]], 45
    )
    path = DEST / f"{kind}-v{row['version']}.log"
    path.write_text(text)
    path.with_suffix(".stderr").write_text(stderr)
    events = []
    for line in text.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict) and event.get("stage"):
            events.append(event)
    tasks = [e for e in events if e["stage"] == "task_result"]
    return kind, {
        "path": str(path),
        "bytes": path.stat().st_size,
        "sha256": file_sha(path),
        "reader_returncode": code,
        "reader_timed_out": timeout,
        "task_result_count": len(tasks),
        "task_ids": [e["instance_id"] for e in tasks],
        "teacher_examples": sum(e.get("teacher_examples", 0) for e in tasks),
        "environment_verified": sum(bool(e.get("environment_verified")) for e in tasks),
        "last_task_result": tasks[-1] if tasks else None,
        "failure_reasons": dict(Counter(e.get("reason") for e in tasks if e.get("reason"))),
        "teacher_errors": dict(
            Counter(e.get("teacher_error") for e in tasks if e.get("teacher_error"))
        ),
        "partial_save_message": "Save partial corpus and resume in the next CPU session" in text,
        "deadline_events": [e for e in events if e["stage"] == "corpus_deadline"],
        "last_stages": [e["stage"] for e in events[-5:]],
    }


def main():
    assert not REPORT.exists(), "Do not overwrite an earlier observation"
    DEST.mkdir(exist_ok=True)
    state = json.loads(chain.STATE.read_text())
    api = KaggleApi()
    api.authenticate()
    jobs = {kind: job for kind, job in state["jobs"].items() if kind.startswith("data_worker_")}
    report = {"at_jst": chain.now(), "jobs": {}, "remote_mutations": False}
    for kind, job in jobs.items():
        target = {"kind": kind, "kernel": job["kernel"], "version": job["version"]}
        before = read_with_deadline(lambda target=target: inspect(target), 90)
        assert before["matches_latest_version"]
        row = {**target, "before": before, "documents": {}}
        report["jobs"][kind] = row
        chain.repair.execution.save(REPORT, report)
        print(
            json.dumps(
                {"kind": kind, "version": job["version"], "status": before.get("version_status")}
            ),
            flush=True,
        )
        if before.get("version_status", {}).get("status") not in {"COMPLETE", "ERROR"}:
            continue
        for name in ("input_manifest.json", "partition_manifest.json", "diagnostics.json"):
            try:
                value, sha = read_with_deadline(
                    lambda name=name, job=job, kind=kind: chain.repair.fetch_json(
                        api,
                        job["kernel"],
                        job["version"],
                        "artifacts/corpus/" + name,
                        DEST / f"{kind}-v{job['version']}",
                    ),
                    90,
                )
                row["documents"][name] = {"sha256": sha, "value": value}
                print(
                    json.dumps(
                        {
                            "kind": kind,
                            "document": name,
                            "sha256": sha,
                            "processed_issues": value.get("processed_issues"),
                            "execution_finished": value.get("execution_finished"),
                        }
                    ),
                    flush=True,
                )
            except Exception as error:
                row["documents"][name] = {"error_type": type(error).__name__}
            chain.repair.execution.save(REPORT, report)
    with ThreadPoolExecutor(max_workers=5) as pool:
        for kind, log in pool.map(log_read, report["jobs"].items()):
            report["jobs"][kind]["log"] = log
    for kind, row in report["jobs"].items():
        after = read_with_deadline(
            lambda row=row: chain.repair.remote_state(api, row["kernel"], row["version"]), 90
        )
        assert after["latest_version"] == row["version"]
        row["after"] = after
        print(
            json.dumps(
                {
                    "kind": kind,
                    "version": row["version"],
                    "status": after["status"],
                    "task_results": row["log"]["task_result_count"],
                    "teacher_examples": row["log"]["teacher_examples"],
                    "partial_save": row["log"]["partial_save_message"],
                }
            ),
            flush=True,
        )
    report["finished_at_jst"] = chain.now()
    chain.repair.execution.save(REPORT, report)


if __name__ == "__main__":
    main()
