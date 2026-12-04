"""Read exact-version startup and log evidence for the five corrected workers."""

# chain initializes the experiment module search path.
# ruff: noqa: I001
import argparse
import json
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from kaggle.api.kaggle_api_extended import KaggleApi

import run_corpus_parallel_20261023 as chain
from api_deadline import read_with_deadline
from data_pipeline import file_sha

ART = chain.ART
RECEIPT = ART / "input_verification_retries_20261023.json"
OUTPUT = ART / "input_verification_retry_observation_20261023.json"


def read_log(item):
    kind, job = item
    path = ART / f"kaggle_{kind}_v{job['version']}_input_fix_20261023.log"
    cmd = ["uv", "run", "kaggle", "kernels", "logs", "-f", job["kernel"]]
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", UV_CACHE_DIR="/tmp/uv-cache")
    try:
        result = subprocess.run(cmd, capture_output=True, timeout=45, env=env)
        stdout, stderr, result_code = result.stdout, result.stderr, result.returncode
    except subprocess.TimeoutExpired as error:
        stdout, stderr, result_code = error.stdout or b"", error.stderr or b"", "reader_timeout_45s"
    assert len(stdout) + len(stderr) < 2_000_000, "Unexpectedly large startup log"
    path.write_bytes(stdout)
    stderr_path = path.with_suffix(".stderr")
    stderr_path.write_bytes(stderr)
    events = []
    for line in stdout.decode(errors="replace").splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict) and "stage" in event:
            events.append(event)
    tasks = [e for e in events if e.get("stage") == "task_result"]
    progress = [
        e
        for e in events
        if e.get("stage", "").startswith(("input_", "dependency_root_", "dependency_view_"))
    ]
    return kind, {
        "path": str(path),
        "sha256": file_sha(path),
        "bytes": len(stdout),
        "stderr_path": str(stderr_path),
        "reader_result": result_code,
        "last_events": events[-5:],
        "last_input_verification_events": progress[-5:],
        "new_task_results_observed": len(tasks),
        "corpus_partition_verified": any(
            e.get("stage") == "corpus_partition_verified" for e in events
        ),
        "input_setup_verified": any(e.get("stage") == "input_setup_verified" for e in events),
        "startup_output_present": bool(stdout.strip()),
        "log_api_500": b"500" in stderr or b"500 Server Error" in stdout,
        "stop_not_inferred_from_reader_timeout": True,
    }


def main():
    receipt = json.loads(RECEIPT.read_text())
    assert receipt["phase"] == "all_five_started"
    jobs = receipt["jobs"]
    api = KaggleApi()
    api.authenticate()
    rows = {}
    for kind, job in jobs.items():
        before = read_with_deadline(
            lambda job=job: chain.repair.remote_state(api, job["kernel"], job["version"]), 120
        )
        assert before["latest_version"] == job["version"]
        rows[kind] = {"version": job["version"], "kernel": job["kernel"], "before": before}
    with ThreadPoolExecutor(max_workers=5) as pool:
        for kind, log in pool.map(read_log, jobs.items()):
            rows[kind]["log"] = log
    for kind, job in jobs.items():
        after = read_with_deadline(
            lambda job=job: chain.repair.remote_state(api, job["kernel"], job["version"]), 120
        )
        assert after["latest_version"] == job["version"]
        rows[kind]["after"] = after
        print(
            json.dumps(
                {
                    "kind": kind,
                    "version": job["version"],
                    "status": after["status"],
                    "log": rows[kind]["log"],
                }
            ),
            flush=True,
        )
    pid = receipt["process_id"]
    proc = Path("/proc") / str(pid)
    locks = subprocess.run(
        ["lslocks", "-o", "PID,TYPE,MODE,PATH", "--noheadings"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    report = {
        "at_jst": chain.now(),
        "jobs": rows,
        "controller": {
            "process_id": pid,
            "exists": proc.exists(),
            "phase": receipt["phase"],
            "finished_at_jst": receipt.get("finished_at_jst"),
            "locks": [
                line.strip()
                for line in locks.splitlines()
                if str(chain.LOCK) in line or str(ART / "execution.lock") in line
            ],
            "children": (proc / "task" / str(pid) / "children").read_text()
            if proc.exists()
            else "",
        },
        "retained_processed_issues": 908,
        "remaining_partition_issues": 4311,
        "recurring_automation": "PAUSED",
        "remote_mutations": False,
    }
    chain.repair.execution.save(OUTPUT, report)
    chain.repair.execution.record(
        {"execution.corpus_parallel.input_verification_start_observation": str(OUTPUT)}
    )
    return report


def record_observation():
    report = json.loads(OUTPUT.read_text())
    receipt = json.loads(RECEIPT.read_text())
    with (
        chain.repair.execution.execution_lock(chain.LOCK),
        chain.repair.execution.execution_lock(ART / "execution.lock"),
    ):
        state = json.loads(chain.STATE.read_text())
        evidence = {}
        running, failed = [], []
        for kind, observed in report["jobs"].items():
            version = observed["version"]
            assert state["jobs"][kind]["version"] == receipt["jobs"][kind]["version"] == version
            remote = observed["after"]
            assert remote["latest_version"] == version
            outcome = remote["status"]["status"]
            job = state["jobs"][kind]
            job.update(
                observation=remote, startup_evidence=str(OUTPUT), additional_retry_authorized=False
            )
            receipt["jobs"][kind]["post_start_observation"] = observed
            prefix = f"execution.jobs.{kind}.{version}"
            evidence[prefix + ".startup_observation"] = observed
            if outcome == "ERROR":
                job.update(phase="failed", failure=remote["status"]["failureMessage"])
                receipt["jobs"][kind]["phase"] = "failed"
                evidence[prefix + ".outcome"] = "failed"
                failed.append(f"{kind[-3:]} v{version}")
            elif outcome == "RUNNING":
                running.append(f"{kind[-3:]} v{version}")
            else:
                raise RuntimeError("Unexpected terminal observation; review before recording")
        assert len(running) == 4 and failed == ["003 v3"]
        receipt.update(
            phase="four_running_one_failed", observation_path=str(OUTPUT), at_jst=chain.now()
        )
        chain.repair.execution.save(RECEIPT, receipt)
        chain.save(state, phase="running_with_failed_worker")
        evidence.update(
            {
                "execution.corpus_parallel.input_verification_retry_phase": receipt["phase"],
                "execution.corpus_parallel.input_verification_start_observation": str(OUTPUT),
            }
        )
        chain.repair.execution.record(evidence, status="running")
        chain.documents(
            "入力検証修正版5本を各1回送信。001 v2・002 v2・004 v3・005 v5は起動ログあり。"
            "001・002では入力探索の進捗ログを確認。003 v3はコード開始前のモデル入力接続でERROR。"
            "新しい課題結果は未確認。追加retryなし、定期監視PAUSED",
            "[起動照合](artifacts/input_verification_retry_observation_20261023.json)を参照。"
            "4本の入力検証と課題処理を確認する。003の追加再実行には別途承認が必要",
        )
    print(
        json.dumps(
            {
                "at_jst": report["at_jst"],
                "running": running,
                "failed": failed,
                "controller": report["controller"],
                "evidence": str(OUTPUT),
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", action="store_true")
    args = parser.parse_args()
    record_observation() if args.record else main()
