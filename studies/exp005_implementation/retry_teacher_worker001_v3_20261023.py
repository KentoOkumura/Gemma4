"""Execute the approved identical worker001 v3 once, then read its startup evidence."""

# chain initializes the experiment module search path.
# ruff: noqa: I001
import argparse
import copy
import json
import os
import re
from pathlib import Path

from kaggle.api.kaggle_api_extended import KaggleApi

import run_corpus_parallel_20261023 as chain
from api_deadline import read_with_deadline
from data_pipeline import file_sha
from inspect_output_inventory import inspect
from retry_teacher_worker003_v4_20261023 import read_process

EXP, ART = chain.EXP, chain.ART
KIND = "data_worker_001"
PREPARATION = ART / "worker001_v2_cancellation_20261023.json"
RECEIPT = ART / "worker001_v3_retry_20261023.json"
OBSERVATION = ART / "worker001_v3_observation_20261023.json"
AUTHORIZATION = "2026-10-23 user: 001だけv3を1回実行する（推奨）"


def other_files(jobs):
    result = {}
    for kind, job in jobs.items():
        if not kind.startswith("data_worker_") or kind == KIND:
            continue
        for path in (
            EXP / f"{EXP.name}_{kind}.py",
            EXP / f"{EXP.name}_{kind}.ipynb",
            EXP / "kaggle" / kind / job["metadata"]["code_file"],
            EXP / "kaggle" / kind / "kernel-metadata.json",
        ):
            result[str(path)] = file_sha(path)
    return result


def execute():
    assert not RECEIPT.exists(), "An attempt receipt already exists; never repeat the push"
    prepared = json.loads(PREPARATION.read_text())
    candidate = prepared["retry_candidate"]
    assert candidate["version"] == 3 and candidate["same_package_as_v2"]
    assert file_sha(EXP / f"{EXP.name}_{KIND}.py") == candidate["source_sha256"]
    kernel = candidate["metadata"]["id"]
    with (
        chain.repair.execution.execution_lock(chain.LOCK),
        chain.repair.execution.execution_lock(ART / "execution.lock"),
    ):
        assert not RECEIPT.exists()
        state = json.loads(chain.STATE.read_text())
        previous = copy.deepcopy(state["jobs"])
        assert previous[KIND]["version"] == 2 and previous[KIND]["phase"] == "cancelled_by_user"
        files = other_files(previous)
        remote = read_with_deadline(
            lambda: inspect({"kind": KIND, "kernel": kernel, "version": 2}), 90
        )
        assert remote["matches_latest_version"] and remote["latest_version"] == 2
        assert remote["version_status"]["status"] == "CANCEL_ACKNOWLEDGED"
        assert (
            not remote["output_inventory"]["files"] and not remote["output_inventory"]["has_more"]
        )
        receipt = {
            "authorization": AUTHORIZATION,
            "at_jst": chain.now(),
            "phase": "prepared",
            "kind": KIND,
            "kernel": kernel,
            "source_version": 2,
            "authorized_target_version": 3,
            "source_inventory": remote,
            "preparation_evidence": str(PREPARATION),
            "candidate": candidate,
            "push_attempted": False,
            "further_retry_authorized": False,
            "recurring_automation": "PAUSED",
            "partition_tasks": 863,
            "retry_starts_from_partition_beginning": True,
            "other_worker_state_before": {
                key: value for key, value in previous.items() if key != KIND
            },
            "other_worker_files_before": files,
        }
        chain.repair.execution.save(RECEIPT, receipt)
        try:
            chain.repair.execution.record(
                {
                    "execution.runner": {
                        "process_id": os.getpid(),
                        "state": "worker001_v3_dispatch",
                        "entrypoint": str(Path(__file__).resolve()),
                        "lock": str(chain.LOCK),
                        "heartbeat": str(RECEIPT),
                    }
                }
            )
            # Recording metrics changes staging inputs; refresh just before push validation.
            metadata = chain.prepare(KIND)
            package = EXP / "kaggle" / KIND / metadata["code_file"]
            assert metadata == candidate["metadata"] == previous[KIND]["metadata"]
            assert file_sha(package) == candidate["package_sha256"]
            assert other_files(state["jobs"]) == files
            receipt.update(
                phase="dispatching",
                push_attempted=True,
                attempt_at_jst=chain.now(),
                metadata=metadata,
            )
            chain.repair.execution.save(RECEIPT, receipt)
            result = chain.repair.execution.make("push-kaggle-notebook", "NOTEBOOK=" + KIND)
            matched = re.search(r"Kernel version (\d+) successfully pushed", result.stdout)
            assert matched and int(matched[1]) == 3, (
                "Uncertain push result; never repeat automatically"
            )
            receipt.update(phase="pushed", version=3, pushed_at_jst=chain.now())
            chain.repair.execution.save(RECEIPT, receipt)
            state["jobs"][KIND] = {
                "phase": "running",
                "version": 3,
                "kernel": kernel,
                "metadata": metadata,
                "pushed_at_jst": receipt["pushed_at_jst"],
                "history": [previous[KIND]],
                "retry_evidence": str(RECEIPT),
                "additional_retry_authorized": False,
            }
            assert all(
                state["jobs"][key] == value
                for key, value in receipt["other_worker_state_before"].items()
            )
            assert other_files(state["jobs"]) == files
            chain.save(state, phase="five_workers_dispatched_controller_finished")
            chain.repair.execution.event(
                "notebook_started", kind=KIND, kernel=kernel, version=3, metadata=metadata
            )
            receipt.update(
                phase="started",
                other_worker_state_preserved=True,
                other_worker_files_preserved=True,
                controller_finished_at_jst=chain.now(),
            )
            chain.repair.execution.save(RECEIPT, receipt)
            chain.repair.execution.record(
                {
                    "execution.jobs.data_worker_001.3.retry_of_version": 2,
                    "execution.jobs.data_worker_001.3.retry_evidence": str(RECEIPT),
                    "execution.corpus_parallel.phase": state["phase"],
                    "execution.corpus_parallel.worker001_v3_retry": str(RECEIPT),
                    "execution.runner.state": "finished",
                    "execution.runner.finished_at_jst": receipt["controller_finished_at_jst"],
                },
                status="running",
            )
            chain.documents(
                "明示承認に従い001だけ同一条件のv3を1回開始。担当863課題を最初から実行し、"
                "v2の94件は引き継ぎに加算しない。他4本を維持。定期監視PAUSED",
                "[001 v3の実行記録](artifacts/worker001_v3_retry_20261023.json)で"
                "起動と新しい課題結果を確認する。追加retryは行わない",
            )
        except Exception as error:
            receipt.update(
                error_type=type(error).__name__, error=str(error)[:1200], attention_required=True
            )
            chain.repair.execution.save(RECEIPT, receipt)
            raise
    print(
        json.dumps(
            {"receipt": str(RECEIPT), "version": 3, "pushed_at_jst": receipt["pushed_at_jst"]}
        ),
        flush=True,
    )


def observe():
    receipt = json.loads(RECEIPT.read_text())
    assert receipt["version"] == 3
    kernel = receipt["kernel"]
    api = KaggleApi()
    api.authenticate()
    before = read_with_deadline(lambda: chain.repair.remote_state(api, kernel, 3), 90)
    assert before["latest_version"] == before["version"] == 3
    directory = ART / "kaggle_metadata" / f"{KIND}-v3"
    code, _, _, timed_out = read_process(
        ["uv", "run", "kaggle", "kernels", "pull", kernel, "-p", str(directory), "-m"], 60
    )
    assert code == 0 and not timed_out, "Metadata unconfirmed; do not repush"
    remote_metadata = json.loads((directory / "kernel-metadata.json").read_text())
    assert not chain.repair.execution.metadata_mismatches(receipt["metadata"], remote_metadata)
    code, stdout, stderr, timed_out = read_process(
        ["uv", "run", "kaggle", "kernels", "logs", "-f", kernel], 45
    )
    log = ART / "kaggle_data_worker_001_v3_start_20261023.log"
    log.write_text(stdout)
    log.with_suffix(".stderr").write_text(stderr)
    after = read_with_deadline(lambda: chain.repair.remote_state(api, kernel, 3), 90)
    assert after["latest_version"] == after["version"] == 3
    events = []
    for line in stdout.splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict) and row.get("stage"):
            events.append(row)
    report = {
        "at_jst": chain.now(),
        "kind": KIND,
        "version": 3,
        "before": before,
        "after": after,
        "metadata_verified": True,
        "log": str(log),
        "log_sha256": file_sha(log),
        "log_bytes": log.stat().st_size,
        "reader_returncode": code,
        "reader_timed_out": timed_out,
        "events": events,
        "new_task_results_observed": sum(e["stage"] == "task_result" for e in events),
        "further_retry_authorized": False,
    }
    chain.repair.execution.save(OBSERVATION, report)
    with (
        chain.repair.execution.execution_lock(chain.LOCK),
        chain.repair.execution.execution_lock(ART / "execution.lock"),
    ):
        state = json.loads(chain.STATE.read_text())
        assert state["jobs"][KIND]["version"] == 3
        state["jobs"][KIND].update(
            observation=after, metadata_verified=True, observation_evidence=str(OBSERVATION)
        )
        assert all(
            state["jobs"][key] == value
            for key, value in receipt["other_worker_state_before"].items()
        )
        assert other_files(state["jobs"]) == receipt["other_worker_files_before"]
        if after["status"]["status"] == "ERROR":
            state["jobs"][KIND]["phase"] = "failed"
            state["phase"] = "running_with_failed_worker"
        chain.save(state)
        receipt.update(
            metadata_verified=True, observation=after, observation_evidence=str(OBSERVATION)
        )
        chain.repair.execution.save(RECEIPT, receipt)
        chain.repair.execution.record(
            {"execution.jobs.data_worker_001.3.startup_observation": str(OBSERVATION)}
        )
    print(
        json.dumps(
            {
                "at_jst": report["at_jst"],
                "status": after["status"],
                "stages": [e["stage"] for e in events],
                "new_task_results_observed": report["new_task_results_observed"],
            }
        ),
        flush=True,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["execute", "observe"])
    {"execute": execute, "observe": observe}[parser.parse_args().action]()
