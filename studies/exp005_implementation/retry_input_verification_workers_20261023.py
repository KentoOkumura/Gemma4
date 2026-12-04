"""One user-authorized corrected version of each stopped teacher worker."""

# chain initializes the experiment module search path before the helper imports.
# ruff: noqa: I001

import argparse
import copy
import json
import os
import re
import shutil
from pathlib import Path

from kaggle.api.kaggle_api_extended import KaggleApi

import run_corpus_parallel_20261023 as chain
from api_deadline import read_with_deadline
from corpus_parallel import parallel_config_digest
from data_pipeline import file_sha
from inspect_output_inventory import inspect

EXP, ART = chain.EXP, chain.ART
RECEIPT = ART / "input_verification_retries_20261023.json"
BUILD = ART / "input_verification_candidates_20261023/build.json"
BACKUP = ART / "input_verification_previous_sources_20261023"
EXPECTED = {f"data_worker_{i:03d}": v for i, v in enumerate([1, 1, 2, 2, 4], 1)}
AUTHORIZATION = (
    "2026-10-23 user: 実行中の5本を停止したので修正済みのものを再実行してください; "
    "each corrected worker once; no additional retry."
)


def save(receipt, **updates):
    receipt.update(at_jst=chain.now(), **updates)
    chain.repair.execution.save(RECEIPT, receipt)


def inspect005():
    state = json.loads(chain.STATE.read_text())
    job = dict(state["jobs"]["data_worker_005"], kind="data_worker_005")
    print(json.dumps(read_with_deadline(lambda: inspect(job), 120), indent=2), flush=True)


def stopped_inventory(job):
    remote = read_with_deadline(lambda: inspect(job), 120)
    assert remote.get("matches_latest_version"), "Current version changed; inspect before sending"
    assert remote.get("version_status", {}).get("status") == "CANCEL_ACKNOWLEDGED", (
        "Cancellation is not yet acknowledged"
    )
    inventory = remote["output_inventory"]
    assert not inventory["has_more"], "Outputs need preservation before restart"
    allowed = {"config.yaml", "project.yml", f"{EXP.name}_{job['kind']}.py"}
    if job["kind"] == "data_worker_005":
        # v4 only copied the fixed tokenizer input into working; these are not task results.
        allowed.update(
            f"teacher_tokenizers/{role}/{name}"
            for role in ("training", "serving")
            for name in (
                "chat_template.jinja",
                "config.json",
                "tokenizer.json",
                "tokenizer_config.json",
            )
        )
    assert all(row["fileName"] in allowed for row in inventory["files"]), (
        "Outputs need preservation before restart"
    )
    return remote


def preflight():
    assert not RECEIPT.exists(), "Existing receipt must be inspected, not replaced"
    old_controller = json.loads((ART / "corpus_partition_retries_20261023.json").read_text())
    assert old_controller["phase"] == "finished_with_blocked_targets"
    assert not (Path("/proc") / str(old_controller["process_id"])).exists()
    state = json.loads(chain.STATE.read_text())
    build = json.loads(BUILD.read_text())
    receipt = {
        "authorization": AUTHORIZATION,
        "phase": "preflight",
        "at_jst": chain.now(),
        "build": str(BUILD),
        "prior_controller_finished": True,
        "recurring_automation": "PAUSED",
        "config_sha256": file_sha(EXP / "config.yaml"),
        "frozen_config_sha256": file_sha(
            EXP / "assets/corpus_workers_001_004_config_20261023.yaml"
        ),
        "consumer_config_sha256": parallel_config_digest(chain.repair.execution.config()),
        "jobs": {},
    }
    for kind, version in EXPECTED.items():
        old = state["jobs"][kind]
        assert old["version"] == version
        candidate = build["workers"][kind]
        assert file_sha(Path(candidate["source"])) == candidate["candidate_source_sha256"]
        assert file_sha(Path(candidate["notebook"])) == candidate["candidate_notebook_sha256"]
        assert file_sha(EXP / Path(candidate["source"]).name) == candidate["original_sha256"]
        job = {"kind": kind, "kernel": old["kernel"], "version": version}
        remote = stopped_inventory(job)
        receipt["jobs"][kind] = {
            "kernel": old["kernel"],
            "source_version": version,
            "target_version": version + 1,
            "source_inventory": remote,
            "candidate": candidate,
            "previous_job": old,
            "phase": "verified_stopped",
            "push_attempted": False,
        }
        print(json.dumps({"kind": kind, "source_version": version, "remote": remote}), flush=True)
    save(receipt, phase="stopped_sources_verified")


def promote():
    receipt = json.loads(RECEIPT.read_text())
    assert (
        receipt["authorization"] == AUTHORIZATION and receipt["phase"] == "stopped_sources_verified"
    )
    assert not BACKUP.exists()
    with (
        chain.repair.execution.execution_lock(chain.LOCK),
        chain.repair.execution.execution_lock(ART / "execution.lock"),
    ):
        BACKUP.mkdir()
        for job in receipt["jobs"].values():
            for extension, key in [(".py", "source"), (".ipynb", "notebook")]:
                source = Path(job["candidate"][key])
                target = EXP / source.name
                assert target.suffix == extension
                shutil.copy2(target, BACKUP / target.name)
                shutil.copy2(source, target)
        assert file_sha(EXP / "config.yaml") == receipt["config_sha256"]
        assert (
            file_sha(EXP / "assets/corpus_workers_001_004_config_20261023.yaml")
            == receipt["frozen_config_sha256"]
        )
        save(receipt, phase="sources_promoted", previous_sources=str(BACKUP))


def prepare():
    receipt = json.loads(RECEIPT.read_text())
    assert receipt["phase"] == "sources_promoted"
    with (
        chain.repair.execution.execution_lock(chain.LOCK),
        chain.repair.execution.execution_lock(ART / "execution.lock"),
    ):
        for kind, job in receipt["jobs"].items():
            metadata = chain.prepare(kind)
            assert metadata == job["previous_job"]["metadata"], (
                "Execution inputs or resources changed"
            )
            package = EXP / "kaggle" / kind / metadata["code_file"]
            chain.repair.execution.command(
                [
                    "uv",
                    "run",
                    "python",
                    "scripts/validate_kaggle_metadata.py",
                    "--package-dir",
                    str(package.parent),
                ]
            )
            job.update(
                metadata=metadata,
                package_sha256=file_sha(package),
                source_sha256=file_sha(EXP / f"{EXP.name}_{kind}.py"),
                phase="prepared",
            )
            assert job["source_sha256"] == job["candidate"]["candidate_source_sha256"]
            save(receipt)
        save(receipt, phase="prepared")


def recover_local_validation():
    """Recover only the proven pre-CLI validation failure, never an uncertain push."""
    receipt = json.loads(RECEIPT.read_text())
    assert receipt["phase"] == "finished_with_attention_required"
    log_path = ART / "input_verification_retry_dispatch_20261023.log"
    log = log_path.read_text()
    marker = "Kaggle metadata validation failed: prepared package is stale; metrics.json differs"
    assert log.count(marker) == 5
    assert ".venv/bin/kaggle kernels push" not in log and "successfully pushed" not in log
    archive = ART / "input_verification_retries_local_validation_20261023.json"
    assert not archive.exists()
    with (
        chain.repair.execution.execution_lock(chain.LOCK),
        chain.repair.execution.execution_lock(ART / "execution.lock"),
    ):
        for kind, job in receipt["jobs"].items():
            assert job["phase"] == "attention_required" and "version" not in job
            assert marker in job["error"]
            job["verified_no_remote_version_created"] = stopped_inventory(
                {"kind": kind, "kernel": job["kernel"], "version": job["source_version"]}
            )
        chain.repair.execution.save(archive, receipt)
        for job in receipt["jobs"].values():
            job["pre_send_validation_failure"] = {
                "archive": str(archive),
                "log": str(log_path),
                "log_sha256": file_sha(log_path),
                "remote_push_executed": False,
                "at_jst": chain.now(),
            }
            job.update(phase="prepared", push_attempted=False)
            job.pop("error", None)
            job.pop("error_type", None)
        save(receipt, phase="prepared")


def execute():
    receipt = json.loads(RECEIPT.read_text())
    assert receipt["authorization"] == AUTHORIZATION and receipt["phase"] == "prepared"
    tests = (ART / "input_verification_retry_tests_20261023.log").read_text()
    match = re.search(r"(\d+) passed in ", tests)
    assert match and int(match[1]) >= 420 and "FAILED" not in tests
    assert "All checks passed!" in (ART / "input_verification_retry_check_20261023.log").read_text()
    assert (
        "validation passed" in (ART / "input_verification_retry_validate_20261023.log").read_text()
    )
    api = KaggleApi()
    api.authenticate()
    with (
        chain.repair.execution.execution_lock(chain.LOCK),
        chain.repair.execution.execution_lock(ART / "execution.lock"),
    ):
        assert file_sha(EXP / "config.yaml") == receipt["config_sha256"]
        assert (
            parallel_config_digest(chain.repair.execution.config())
            == receipt["consumer_config_sha256"]
        )
        state = json.loads(chain.STATE.read_text())
        save(
            receipt,
            phase="dispatching_authorized_five",
            process_id=os.getpid(),
            tests_passed=int(match[1]),
        )
        chain.repair.execution.record(
            {
                "execution.runner": {
                    "process_id": os.getpid(),
                    "state": "input_verification_retries",
                    "entrypoint": str(Path(__file__).resolve()),
                    "lock": str(chain.LOCK),
                    "heartbeat": str(RECEIPT),
                },
                "execution.corpus_parallel.input_verification_retries": str(RECEIPT),
            }
        )
        for kind, job in receipt["jobs"].items():
            assert not job["push_attempted"] and job["phase"] == "prepared"
            try:
                job["source_rechecked"] = stopped_inventory(
                    {"kind": kind, "kernel": job["kernel"], "version": job["source_version"]}
                )
                assert file_sha(EXP / f"{EXP.name}_{kind}.py") == job["source_sha256"]
                # Recording the runner / previous worker changes staged metrics.json.
                # Refresh staging immediately before validation; executable bytes stay fixed.
                assert chain.prepare(kind) == job["metadata"]
                assert (
                    file_sha(EXP / "kaggle" / kind / job["metadata"]["code_file"])
                    == job["package_sha256"]
                )
                previous = copy.deepcopy(state["jobs"])
                assert previous[kind]["version"] == job["source_version"]
                job.update(phase="dispatching", push_attempted=True, attempt_at_jst=chain.now())
                save(receipt)  # A missing or uncertain response never permits a second send.
                result = chain.repair.execution.make("push-kaggle-notebook", "NOTEBOOK=" + kind)
                match = re.search(r"Kernel version (\d+) successfully pushed", result.stdout)
                assert match and int(match[1]) == job["target_version"], (
                    "Push outcome uncertain; never repeat"
                )
                job.update(phase="pushed", version=int(match[1]), pushed_at_jst=chain.now())
                save(receipt)
                old = previous[kind]
                old.update(
                    phase="cancelled_by_user",
                    observation=job["source_rechecked"],
                    cancellation_evidence=str(RECEIPT),
                )
                state["jobs"][kind] = {
                    "phase": "running",
                    "version": job["version"],
                    "kernel": job["kernel"],
                    "metadata": job["metadata"],
                    "pushed_at_jst": job["pushed_at_jst"],
                    "history": [old],
                    "retry_evidence": str(RECEIPT),
                    "additional_retry_authorized": False,
                }
                assert all(state["jobs"][k] == v for k, v in previous.items() if k != kind)
                chain.save(
                    state, phase="input_verification_corrected_workers", process_id=os.getpid()
                )
                chain.repair.execution.event(
                    "notebook_started",
                    kind=kind,
                    kernel=job["kernel"],
                    version=job["version"],
                    metadata=job["metadata"],
                )
                read_with_deadline(
                    lambda kind=kind, job=job: chain.repair.execution.verify_remote_metadata(
                        kind, job["metadata"], job["version"]
                    ),
                    120,
                )
                remote = read_with_deadline(
                    lambda job=job: chain.repair.remote_state(api, job["kernel"], job["version"]),
                    120,
                )
                assert remote["latest_version"] == remote["version"] == job["version"]
                job.update(
                    phase="started",
                    observation=remote,
                    metadata_verified=True,
                    further_retry_authorized=False,
                )
                state["jobs"][kind].update(observation=remote, metadata_verified=True)
                chain.save(state)
                save(receipt)
                chain.repair.execution.record(
                    {
                        f"execution.jobs.{kind}.{job['version']}.retry_of_version": job[
                            "source_version"
                        ],
                        f"execution.jobs.{kind}.{job['version']}.retry_evidence": str(RECEIPT),
                    }
                )
                print(
                    json.dumps(
                        {
                            "stage": "corrected_worker_started",
                            "kind": kind,
                            "version": job["version"],
                            "at_jst": chain.now(),
                        }
                    ),
                    flush=True,
                )
            except Exception as error:
                job.update(
                    phase="attention_required",
                    error_type=type(error).__name__,
                    error=str(error)[:1000],
                )
                save(receipt)
                print(
                    json.dumps(
                        {
                            "stage": "worker_retry_attention_required",
                            "kind": kind,
                            "error_type": type(error).__name__,
                        }
                    ),
                    flush=True,
                )
        complete = all(job["phase"] == "started" for job in receipt["jobs"].values())
        save(
            receipt,
            phase="all_five_started" if complete else "finished_with_attention_required",
            finished_at_jst=chain.now(),
        )
        chain.repair.execution.record(
            {
                "execution.runner.state": "finished",
                "execution.corpus_parallel.input_verification_retry_phase": receipt["phase"],
            },
            status="running",
        )
        labels = [
            f"{kind[-3:]} v{job['version']}"
            for kind, job in receipt["jobs"].items()
            if job["phase"] == "started"
        ]
        chain.documents(
            "ユーザー停止後の入力検証修正版を各1回開始: "
            + "、".join(labels)
            + "。既存入力・課題分割を維持。新しい進捗ログを確認する。定期監視PAUSED",
            "[5本の再実行記録](artifacts/input_verification_retries_20261023.json)でversion別の入力検証・課題処理を確認する。追加retryは行わない",
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action",
        choices=[
            "inspect005",
            "preflight",
            "promote",
            "prepare",
            "recover_local_validation",
            "execute",
        ],
    )
    globals()[parser.parse_args().action]()
