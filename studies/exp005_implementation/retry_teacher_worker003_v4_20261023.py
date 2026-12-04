"""Dispatch the explicitly authorized worker003 v4 once; observe without retrying."""

# chain initializes the experiment module search path.
# ruff: noqa: I001
import argparse
import copy
import json
import os
import re
import signal
import subprocess
from pathlib import Path

from kaggle.api.kaggle_api_extended import KaggleApi

import run_corpus_parallel_20261023 as chain
from api_deadline import read_with_deadline
from corpus_parallel import parallel_config_digest
from data_pipeline import file_sha
from inspect_output_inventory import inspect

EXP, ART = chain.EXP, chain.ART
KIND = "data_worker_003"
FIX = ART / "worker003_tokenizer_repair_20261023.json"
RECEIPT = ART / "worker003_v4_retry_20261023.json"
OBSERVATION = ART / "worker003_v4_observation_20261023.json"
AUTHORIZATION = "2026-10-23 user: 003だけ修正版v4を1回実行する（推奨）"


def read_process(argv, timeout):
    process = subprocess.Popen(
        argv,
        cwd=chain.repair.execution.ROOT,
        env=chain.repair.execution.ENV,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        start_new_session=True,
    )
    timed_out = False
    try:
        stdout, stderr = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        os.killpg(process.pid, signal.SIGTERM)
        try:
            stdout, stderr = process.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            stdout, stderr = process.communicate()
    return process.returncode, stdout, stderr, timed_out


def execute():
    assert not RECEIPT.exists(), "Authorization already has a receipt; never resend"
    fix = json.loads(FIX.read_text())
    assert fix["phase"] == "verified_ready_for_user_retry_decision"
    assert fix["tests_passed"] == 422 and fix["check_exp_passed"] and fix["validate_exp_passed"]
    assert fix["source_version"] == 3 and fix["candidate_version"] == 4
    source = EXP / f"{EXP.name}_{KIND}.py"
    for path, key in (
        (source, "source_sha256"),
        (source.with_suffix(".ipynb"), "notebook_sha256"),
        (EXP / "config.yaml", "config_sha256"),
        (EXP / "assets/corpus_worker003_config_20261023.yaml", "bootstrap_config_sha256"),
    ):
        assert file_sha(path) == fix[key], f"Changed since validation: {path}"
    assert parallel_config_digest(chain.repair.execution.config()) == fix["consumer_config_sha256"]
    assert all(file_sha(Path(path)) == sha for path, sha in fix["other_worker_files"].items())
    api = KaggleApi()
    api.authenticate()
    assert read_with_deadline(lambda: api.dataset_status(fix["dataset"]), 90) == "ready"
    rows = read_with_deadline(
        lambda: api.dataset_list(mine=True, search=fix["dataset"].split("/")[1]), 90
    )
    dataset = next(row for row in rows if row and row.ref == fix["dataset"])
    assert dataset.is_private and dataset.current_version_number == fix["dataset_version"] == 1
    kernel = fix["metadata"]["id"]
    with (
        chain.repair.execution.execution_lock(chain.LOCK),
        chain.repair.execution.execution_lock(ART / "execution.lock"),
    ):
        assert not RECEIPT.exists()
        state = json.loads(chain.STATE.read_text())
        previous = copy.deepcopy(state["jobs"])
        assert previous[KIND]["version"] == 3 and previous[KIND]["phase"] == "failed"
        remote = read_with_deadline(
            lambda: inspect({"kind": KIND, "kernel": kernel, "version": 3}), 90
        )
        assert remote["matches_latest_version"] and remote["latest_version"] == 3
        assert remote["version_status"]["status"] == "ERROR"
        assert "ERRORED_MOUNTING_DATASET" in remote["version_status"].get("failureMessage", "")
        assert (
            not remote["output_inventory"]["files"] and not remote["output_inventory"]["has_more"]
        )
        receipt = {
            "authorization": AUTHORIZATION,
            "at_jst": chain.now(),
            "phase": "prepared",
            "kind": KIND,
            "kernel": kernel,
            "source_version": 3,
            "authorized_target_version": 4,
            "source_inventory": remote,
            "repair_evidence": str(FIX),
            "push_attempted": False,
            "recurring_automation": "PAUSED",
            "further_retry_authorized": False,
            "other_worker_state_before": {
                key: value for key, value in previous.items() if key != KIND
            },
        }
        chain.repair.execution.save(RECEIPT, receipt)
        try:
            chain.repair.execution.record(
                {
                    "execution.runner": {
                        "process_id": os.getpid(),
                        "state": "worker003_v4_dispatch",
                        "entrypoint": str(Path(__file__).resolve()),
                        "lock": str(chain.LOCK),
                        "heartbeat": str(RECEIPT),
                    }
                }
            )
            # Refresh staged metrics after recording the runner, before push validation.
            metadata = chain.prepare(KIND)
            assert metadata == fix["metadata"] and metadata["model_sources"] == []
            assert metadata["dataset_sources"] == [
                *previous[KIND]["metadata"]["dataset_sources"],
                fix["dataset"],
            ]
            package = EXP / "kaggle" / KIND / metadata["code_file"]
            assert file_sha(package) == fix["package_sha256"]
            receipt.update(
                phase="dispatching",
                push_attempted=True,
                attempt_at_jst=chain.now(),
                metadata=metadata,
                package_sha256=file_sha(package),
            )
            chain.repair.execution.save(RECEIPT, receipt)
            result = chain.repair.execution.make("push-kaggle-notebook", "NOTEBOOK=" + KIND)
            match = re.search(r"Kernel version (\d+) successfully pushed", result.stdout)
            assert match and int(match[1]) == 4, "Uncertain push outcome; never repeat"
            receipt.update(phase="pushed", version=4, pushed_at_jst=chain.now())
            chain.repair.execution.save(RECEIPT, receipt)
            state["jobs"][KIND] = {
                "phase": "running",
                "version": 4,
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
            assert all(
                file_sha(Path(path)) == sha for path, sha in fix["other_worker_files"].items()
            )
            chain.save(state, phase="five_workers_dispatched_controller_finished")
            chain.repair.execution.event(
                "notebook_started", kind=KIND, kernel=kernel, version=4, metadata=metadata
            )
            receipt.update(other_worker_state_preserved=True, other_worker_files_preserved=True)
            repair_key = "execution.corpus_parallel.worker003_tokenizer_repair."
            chain.repair.execution.record(
                {
                    "execution.jobs.data_worker_003.4.retry_of_version": 3,
                    "execution.jobs.data_worker_003.4.retry_evidence": str(RECEIPT),
                    repair_key + "phase": "authorized_v4_pushed_once",
                    repair_key + "remote_push_performed": True,
                    repair_key + "retry_evidence": str(RECEIPT),
                    repair_key + "additional_retry_authorized": False,
                    "execution.runner.state": "finished",
                },
                status="running",
            )
            chain.documents(
                "明示承認に従い003だけ修正版v4を1回開始。固定tokenizer Datasetへ切り替え、"
                "他4本の実行・ファイル・stateを維持。定期監視PAUSED",
                "[003 v4の実行記録](artifacts/worker003_v4_retry_20261023.json)で"
                "入力検証と新規課題件数を確認する。追加retryは行わない",
            )
            receipt.update(phase="started", controller_finished_at_jst=chain.now())
            chain.repair.execution.save(RECEIPT, receipt)
        except Exception as error:
            receipt.update(
                error_type=type(error).__name__, error=str(error)[:1200], attention_required=True
            )
            chain.repair.execution.save(RECEIPT, receipt)
            raise
    print(
        json.dumps({"receipt": str(RECEIPT), "version": 4, "at_jst": receipt["pushed_at_jst"]}),
        flush=True,
    )


def observe():
    receipt = json.loads(RECEIPT.read_text())
    assert receipt["version"] == 4
    api = KaggleApi()
    api.authenticate()
    kernel = receipt["kernel"]
    before = read_with_deadline(lambda: chain.repair.remote_state(api, kernel, 4), 90)
    assert before["latest_version"] == before["version"] == 4
    directory = ART / "kaggle_metadata" / f"{KIND}-v4"
    code, stdout, stderr, timeout = read_process(
        ["uv", "run", "kaggle", "kernels", "pull", kernel, "-p", str(directory), "-m"], 60
    )
    assert code == 0 and not timeout, "Metadata read unconfirmed; do not repush"
    remote_metadata = json.loads((directory / "kernel-metadata.json").read_text())
    assert not chain.repair.execution.metadata_mismatches(receipt["metadata"], remote_metadata)
    code, stdout, stderr, timeout = read_process(
        ["uv", "run", "kaggle", "kernels", "logs", "-f", kernel], 45
    )
    log = ART / f"kaggle_{KIND}_v4_tokenizer_start_20261023.log"
    log.write_text(stdout)
    log.with_suffix(".stderr").write_text(stderr)
    after = read_with_deadline(lambda: chain.repair.remote_state(api, kernel, 4), 90)
    assert after["latest_version"] == after["version"] == 4
    events = []
    for line in stdout.splitlines():
        start = line.find("{")
        if start < 0:
            continue
        try:
            event = json.loads(line[start:])
        except json.JSONDecodeError:
            continue
        if isinstance(event, dict) and event.get("stage"):
            events.append(event)
    report = {
        "at_jst": chain.now(),
        "kind": KIND,
        "version": 4,
        "before": before,
        "after": after,
        "metadata_verified": True,
        "log": str(log),
        "log_sha256": file_sha(log),
        "log_bytes": log.stat().st_size,
        "reader_timed_out": timeout,
        "reader_returncode": code,
        "events": events,
        "further_retry_authorized": False,
    }
    chain.repair.execution.save(OBSERVATION, report)
    with (
        chain.repair.execution.execution_lock(chain.LOCK),
        chain.repair.execution.execution_lock(ART / "execution.lock"),
    ):
        state = json.loads(chain.STATE.read_text())
        assert state["jobs"][KIND]["version"] == 4
        state["jobs"][KIND].update(
            observation=after, metadata_verified=True, observation_evidence=str(OBSERVATION)
        )
        assert all(
            state["jobs"][key] == value
            for key, value in receipt["other_worker_state_before"].items()
        )
        if after["status"]["status"] == "ERROR":
            state["jobs"][KIND]["phase"] = "failed"
            state["phase"] = "running_with_failed_worker"
        chain.save(state)
        receipt.update(
            observation=after, metadata_verified=True, observation_evidence=str(OBSERVATION)
        )
        chain.repair.execution.save(RECEIPT, receipt)
        chain.repair.execution.record(
            {"execution.jobs.data_worker_003.4.startup_observation": str(OBSERVATION)}
        )
    print(
        json.dumps(
            {
                "at_jst": report["at_jst"],
                "status": after["status"],
                "log_bytes": report["log_bytes"],
                "stages": [item["stage"] for item in events],
            }
        ),
        flush=True,
    )


def record_startup():
    report = json.loads(OBSERVATION.read_text())
    fix = json.loads(FIX.read_text())
    assert report["version"] == 4 and report["metadata_verified"]
    assert file_sha(Path(report["log"])) == report["log_sha256"]
    tokenizer = next(
        e for e in report["events"] if e["stage"] == "teacher_tokenizer_input_verified"
    )
    policy = chain.repair.execution.config()["runtime"]["kaggle"][KIND]["tokenizer_input"]
    assert tokenizer["manifest_sha256"] == fix["manifest_sha256"] == policy["manifest_sha256"]
    assert tokenizer["verified_file_count"] == 8 and tokenizer["model_weights_loaded"] is False
    wheels = next(e for e in report["events"] if e["stage"] == "official_wheels_verified")
    summary = {
        "at_jst": report["at_jst"],
        "version": 4,
        "tokenizer_verified_files": 8,
        "tokenizer_manifest_sha256": tokenizer["manifest_sha256"],
        "official_wheels_verified_files": wheels["verified_files"],
        "new_task_results_observed": sum(e["stage"] == "task_result" for e in report["events"]),
        "startup_confirmed": True,
        "source_version_mount_failure_resolved": True,
        "evidence": str(OBSERVATION),
    }
    with (
        chain.repair.execution.execution_lock(chain.LOCK),
        chain.repair.execution.execution_lock(ART / "execution.lock"),
    ):
        receipt = json.loads(RECEIPT.read_text())
        receipt["startup_verification"] = summary
        chain.repair.execution.save(RECEIPT, receipt)
        repair_key = "execution.corpus_parallel.worker003_tokenizer_repair."
        chain.repair.execution.record(
            {
                "execution.jobs.data_worker_003.4.startup_verification": summary,
                repair_key + "kaggle_recovery_verified": True,
                "execution.corpus_parallel.phase": "five_workers_dispatched_controller_finished",
                "execution.runner.finished_at_jst": receipt["controller_finished_at_jst"],
            }
        )
        chain.documents(
            "003修正版v4を1回開始し、Kaggleでtokenizer全8ファイルのSHA一致と公式wheel41ファイルの検証完了を確認。"
            "他4本を維持。新規課題結果はまだ未確認。定期監視PAUSED",
            "[003 v4の起動確認](artifacts/worker003_v4_observation_20261023.json)の後、"
            "入力検証の続きと新規課題結果を確認する。追加retryは行わない",
        )
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["execute", "observe", "record"])
    args = parser.parse_args()
    {"execute": execute, "observe": observe, "record": record_startup}[args.action]()
