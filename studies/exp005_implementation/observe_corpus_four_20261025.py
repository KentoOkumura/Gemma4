"""Bounded version-specific observations; never download large outputs or mutate jobs."""

# ruff: noqa: I001
import argparse
import fcntl
import json
import os
from concurrent.futures import ThreadPoolExecutor

import inspect_teacher_results_20261024 as logs
import run_corpus_four_20261025 as run


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("tag")
    args = parser.parse_args()
    assert args.tag.replace("_", "").isalnum()
    report_path = run.ART / f"corpus_four_observation_{args.tag}_20261025.json"
    assert not report_path.exists()
    state = json.loads(run.STATE.read_text())
    plan = json.loads(run.PLAN.read_text())
    jobs = {"data_worker_001": plan["active_worker"], **state["jobs"]}
    if all(k in jobs for k in run.WORKERS):
        jobs.pop(run.KIND)
    api = run.KaggleApi()
    api.authenticate()
    report = {
        "at_jst": run.old.chain.now(),
        "phase": state["phase"],
        "jobs": {},
        "remote_mutations": False,
    }
    for kind, spec in jobs.items():
        before = run.old.observe(api, spec)
        report["jobs"][kind] = {
            "kernel": spec["kernel"],
            "version": spec["version"],
            "before": before,
        }
        print(
            json.dumps({"kind": kind, "version": spec["version"], "status": before["status"]}),
            flush=True,
        )
    logs.DEST = run.ART / f"corpus_four_logs_{args.tag}_20261025"
    logs.DEST.mkdir(exist_ok=True)
    with ThreadPoolExecutor(max_workers=5) as pool:
        for kind, log in pool.map(logs.log_read, report["jobs"].items()):
            row = report["jobs"][kind]
            row["log"] = log
            events = []
            for line in (logs.DEST / f"{kind}-v{row['version']}.log").read_text().splitlines():
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                if isinstance(event, dict) and event.get("stage"):
                    events.append(event)
            row["last_events"] = events[-4:]
            row["after"] = run.old.observe(api, row)
            print(
                json.dumps(
                    {
                        "kind": kind,
                        "version": row["version"],
                        "status": row["after"]["status"],
                        "tasks": log["task_result_count"],
                        "last_events": row["last_events"],
                    },
                    ensure_ascii=False,
                ),
                flush=True,
            )
    pid = state.get("process_id")
    report["runner"] = {
        "process_id": pid,
        "process_alive": bool(pid and os.path.exists(f"/proc/{pid}")),
    }
    report["locks"] = {}
    for path in (run.LOCK, run.ART / "execution.lock"):
        with path.open("a") as stream:
            try:
                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                report["locks"][str(path)] = "held"
            else:
                report["locks"][str(path)] = "free"
                fcntl.flock(stream, fcntl.LOCK_UN)
    run.setup.assert_worker001_unchanged()
    report["worker001_files_config_state_unchanged"] = True
    report["finished_at_jst"] = run.old.chain.now()
    run.old.chain.repair.execution.save(report_path, report)


if __name__ == "__main__":
    main()
