"""Launch the authorized three-task teacher continuation once; observe without retries."""

# ruff: noqa: I001
import argparse
import json
import os
import re
from pathlib import Path

from kaggle.api.kaggle_api_extended import KaggleApi

import build_hydrus_teacher_20261030 as setup
import run_remaining_20261029 as previous
from api_deadline import read_with_deadline
from data_pipeline import file_sha
from inspect_output_inventory import inspect
from inspect_teacher_round5_20261029 import events
from retry_teacher_worker003_v4_20261023 import read_process

EXP, ART, execution = setup.EXP, setup.ART, setup.execution
chain = previous.chain
STATE = ART / "hydrus_teacher_run_20261030.json"


def assert_prepared():
    prepared = json.loads(setup.PLAN_PATH.read_text())
    entry, partition = setup.build_plan()
    assert prepared["entry"]["plan_sha256"] == entry["plan_sha256"]
    assert prepared["partition"] == partition
    assert all(file_sha(Path(p)) == sha for p, sha in prepared["protected_source_files"].items())
    assert file_sha(EXP / f"{EXP.name}_{setup.KIND}.py") == prepared["source_sha256"]
    assert file_sha(EXP / "assets/data_hydrus_config_20261030.yaml") == prepared["config_sha256"]
    return prepared


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["launch", "observe"])
    args = parser.parse_args()
    with execution.execution_lock(ART / "execution.lock"):
        api = KaggleApi()
        api.authenticate()
        if args.action == "launch":
            assert not STATE.exists(), "Prior dispatch attempted; do not retry"
            prepared = assert_prepared()
            for target in ("check-exp", "test-exp", "validate-exp"):
                text = (ART / f"hydrus_teacher_{target}_20261030.log").read_text()
                assert text.strip() and "FAILED" not in text and "Traceback" not in text
                if target == "test-exp":
                    assert re.search(r"\b\d+ passed", text) and " failed" not in text
                elif target == "check-exp":
                    assert "files already formatted" in text
                else:
                    assert "experiment validation passed (strict)" in text
            diag = read_with_deadline(
                lambda: inspect(
                    {
                        "kind": "hydrus_diagnostic",
                        "kernel": "kentookumura/exp005-hydrus-diagnostic",
                        "version": 2,
                    }
                ),
                90,
            )
            assert diag["matches_latest_version"]
            assert diag["version_status"]["status"] in {"CANCEL_ACKNOWLEDGED", "COMPLETE"}
            audit = json.loads((ART / "corpus_verify_round7_run_20261030.json").read_text())
            current_audit = read_with_deadline(lambda: inspect(audit), 90)
            assert current_audit["matches_latest_version"]
            assert current_audit["version_status"]["status"] == "COMPLETE"
            metadata = chain.prepare(setup.KIND)
            checked = json.loads((ART / "hydrus_teacher_package_checked_20261030.json").read_text())
            package = EXP / "kaggle" / setup.KIND
            assert checked["all_embedded_files_verified"] and checked["notebook_matches_source"]
            assert file_sha(package / metadata["code_file"]) == checked["package_sha256"]
            assert file_sha(package / "kernel-metadata.json") == checked["metadata_sha256"]
            assert checked["source_sha256"] == prepared["source_sha256"]
            assert checked["task_ids"] == prepared["partition"]["groups"][0]["task_ids"]
            assert not metadata["enable_gpu"] and not metadata["enable_internet"]
            assert not metadata.get("machine_shape") and metadata["model_sources"] == []
            read_with_deadline(lambda: chain.repair.ensure_new_kernel(api, metadata), 90)
            job = {
                "kind": setup.KIND,
                "kernel": metadata["id"],
                "version": 1,
                "phase": "dispatching",
                "launcher_pid": os.getpid(),
                "metadata": metadata,
                "authorization": prepared["entry"]["plan"]["authorization"],
                "at_jst": chain.now(),
                "assigned_task_ids": prepared["partition"]["groups"][0]["task_ids"],
                "source_sha256": prepared["source_sha256"],
                "package_sha256": file_sha(EXP / "kaggle" / setup.KIND / metadata["code_file"]),
                "verification_sha256": prepared["entry"]["verification_sha256"],
                "prior_diagnostic_observation": diag,
                "additional_retry_authorized": False,
                "automation_status": "PAUSED",
            }
            execution.save(STATE, job)
            with (EXP / "SESSION_NOTES.md").open("a") as stream:
                stream.write(
                    f"\n- {job['at_jst']} Hydrus3課題の教師生成初回v1。"
                    "CPU・internet無効・model入力なしを送信metadataで確認。"
                    "CPUのためGPU quota確認は対象外。"
                    "保存検証receiptと残り3課題を照合し1回だけpush。\n"
                )
            response = execution.make("push-kaggle-notebook", "NOTEBOOK=" + setup.KIND)
            match = re.search(r"Kernel version (\d+) successfully pushed", response.stdout)
            assert match and int(match[1]) == 1, "Uncertain push; never repeat"
            job.update(phase="running", pushed_at_jst=chain.now())
            execution.save(STATE, job)
            read_with_deadline(
                lambda: execution.verify_remote_metadata(setup.KIND, metadata, 1), 90
            )
            job["remote_metadata_verified"] = True
            execution.save(STATE, job)
            assert_prepared()
        job = json.loads(STATE.read_text())
        observation = read_with_deadline(lambda: inspect(job), 90)
        assert observation["matches_latest_version"]
        code, stdout, stderr, timeout = read_process(
            ["uv", "run", "kaggle", "kernels", "logs", "-f", job["kernel"]], 25
        )
        path = ART / "data_hydrus_v1_20261030.log"
        path.write_text(stdout)
        path.with_suffix(".stderr").write_text(stderr)
        rows = events(path)
        job["latest"] = {
            "observed_at_jst": chain.now(),
            "observation": observation,
            "log": {
                "path": str(path),
                "sha256": file_sha(path),
                "bytes": len(stdout.encode()),
                "reader_returncode": code,
                "reader_timeout": timeout,
            },
            "last_events": rows[-6:],
            "task_results": [r for r in rows if r["stage"] == "task_result"],
            "startup_confirmed": bool(rows),
        }
        if observation["version_status"]["status"] == "COMPLETE":
            job["phase"] = "complete_pending_output_validation"
        elif observation["version_status"]["status"] in {"ERROR", "CANCEL_ACKNOWLEDGED"}:
            job["phase"] = "stopped_retry_not_authorized"
        execution.save(STATE, job)
        print(
            json.dumps(
                {
                    "kernel": job["kernel"],
                    "version": 1,
                    "phase": job["phase"],
                    "status": observation["version_status"],
                    "startup_confirmed": bool(rows),
                    "last_stage": rows[-1]["stage"] if rows else None,
                    "task_results": job["latest"]["task_results"],
                }
            ),
            flush=True,
        )


if __name__ == "__main__":
    main()
