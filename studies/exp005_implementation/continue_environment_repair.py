"""Continue only the two authorized repair jobs, then exit without retrying them."""

import argparse
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import run_environment_repair as repair

execution = repair.execution
ROOT = repair.EXP.parents[1]
CONTROL = execution.ARTIFACTS / "environment_repair_continuation.json"
LOCK = execution.ARTIFACTS / "environment_repair_continuation.lock"
LOG = execution.ARTIFACTS / "environment_repair_continuation.log"
COMPATIBILITY = False


def configure_compatibility():
    global CONTROL, LOCK, LOG, COMPATIBILITY
    repair.configure_compatibility()
    COMPATIBILITY = True
    CONTROL = execution.ARTIFACTS / "environment_compatibility_continuation.json"
    LOCK = execution.ARTIFACTS / "environment_compatibility_continuation.lock"
    LOG = execution.ARTIFACTS / "environment_compatibility_continuation.log"


def next_action(state):
    jobs = state["jobs"]
    preparation = jobs.get(repair.KINDS[0], {})
    if preparation.get("phase") not in {"running", "verified"}:
        raise RuntimeError("Preparation is absent, failed, or its dispatch is uncertain")
    if preparation["phase"] != "verified":
        return "observe", repair.KINDS[0]
    verification = jobs.get(repair.KINDS[1])
    if verification is None:
        return "launch", repair.KINDS[1]
    if verification.get("phase") == "verified":
        return None
    if verification.get("phase") != "running":
        raise RuntimeError("Verification failed or its dispatch is uncertain; no automatic retry")
    return "observe", repair.KINDS[1]


def report(phase, **details):
    value = {
        "pid": os.getpid(),
        "at": repair.now(),
        "phase": phase,
        "lock_path": str(LOCK),
        "log_path": str(LOG),
        "scope": list(repair.KINDS),
        "additional_retry_allowed": False,
        **details,
    }
    execution.save(CONTROL, value)
    print(json.dumps(value), flush=True)
    if phase in {"started", "finished", "stopped"}:
        key = (
            "environment_compatibility_continuation"
            if COMPATIBILITY
            else "environment_repair_continuation"
        )
        execution.record({f"execution.{key}": value})


def current_note(message):
    notes = repair.EXP / "SESSION_NOTES.md"
    notes.write_text(
        re.sub(
            r"(## 現在の作業\n\n).*?(?=\n## )",
            r"\g<1>- " + message + f" [実行証拠](artifacts/{repair.STATE.name})を参照する。\n",
            notes.read_text(),
            count=1,
            flags=re.S,
        )
    )
    readme = repair.EXP / "README.md"
    readme.write_text(
        re.sub(
            r"^- 次:.*$",
            "- 次: " + message + " [実行記録](SESSION_NOTES.md)を参照する。",
            readme.read_text(),
            count=1,
            flags=re.M,
        )
    )


def collect_log(kind, job):
    path = execution.ARTIFACTS / f"kaggle_{kind}_v{job['version']}.log"
    with path.open("w") as output:
        # A local streaming deadline does not stop the remote Notebook.
        result = subprocess.run(
            ["timeout", "45s", "uv", "run", "kaggle", "kernels", "logs", "-f", job["kernel"]],
            cwd=ROOT,
            stdout=output,
            stderr=subprocess.STDOUT,
        )
    if result.returncode not in {0, 124}:
        print(
            json.dumps({"log_collection_error": result.returncode, "path": str(path)}), flush=True
        )


def run(interval):
    with execution.execution_lock(LOCK):
        try:
            report("started")
            while True:
                state = json.loads(repair.STATE.read_text())
                action = next_action(state)
                if action is None:
                    summary = state["jobs"][repair.KINDS[1]]["summary"]
                    count = summary["environment_verified"]
                    current_note(
                        f"{len(summary['tasks'])}課題の修復検証が終了し、環境検証通過は{count}件。"
                        "結果から教師生成へ戻る条件を判断する。"
                    )
                    report("finished", result=str(repair.STATE))
                    execution.record(
                        {
                            "execution.stage": "environment_compatibility_finished"
                            if COMPATIBILITY
                            else "environment_repair_finished",
                        },
                        status="debug_completed" if count else "failed",
                    )
                    return
                operation, kind = action
                report(operation, kind=kind)
                repair.main(operation, kind)
                state = json.loads(repair.STATE.read_text())
                job = state["jobs"][kind]
                if job["phase"] == "running":
                    current_note(
                        f"Kaggleの`{kind} v{job['version']}`を実行中。"
                        "今回の2工程の結果保存まで継続し、定期監視は停止設定を維持する。"
                    )
                if job["phase"] in {"running", "verified", "failed"}:
                    collect_log(kind, job)
                # This records logs as observations, not as proof of computation.
                if not COMPATIBILITY:
                    subprocess.run(
                        [
                            sys.executable,
                            str(Path(__file__).with_name("record_environment_repair_progress.py")),
                        ],
                        cwd=ROOT,
                        check=True,
                    )
                state = json.loads(repair.STATE.read_text())
                upcoming = next_action(state)
                if upcoming and upcoming[0] == "observe":
                    report("waiting", kind=upcoming[1])
                    time.sleep(interval)
        except Exception as error:
            report("stopped", error=str(error))
            current_note(
                "修復検証の継続処理が停止した。保存済みの状態と停止理由を確認して対応を判断する。"
            )
            raise


def detach(interval):
    # Detect an existing continuation before starting another process.
    with execution.execution_lock(LOCK):
        next_action(json.loads(repair.STATE.read_text()))
    with LOG.open("a") as output:
        child = subprocess.Popen(
            [
                sys.executable,
                str(Path(__file__).resolve()),
                "--interval",
                str(interval),
                *(["--compatibility"] if COMPATIBILITY else []),
            ],
            cwd=ROOT,
            stdin=subprocess.DEVNULL,
            stdout=output,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
    print(json.dumps({"pid": child.pid, "control": str(CONTROL), "log": str(LOG)}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--compatibility", action="store_true")
    parser.add_argument("--detach", action="store_true")
    parser.add_argument("--interval", type=int, default=120)
    args = parser.parse_args()
    if args.compatibility:
        configure_compatibility()
    if args.interval < 30:
        parser.error("Observation interval must be at least 30 seconds")
    detach(args.interval) if args.detach else run(args.interval)
