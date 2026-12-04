"""Execute the explicitly approved Hydrus v2 once and observe that exact version."""

# ruff: noqa: I001
import argparse
import json
import re
from pathlib import Path

from kaggle.api.kaggle_api_extended import KaggleApi

import run_remaining_20261026 as run
from api_deadline import read_with_deadline
from data_pipeline import file_sha
from inspect_output_inventory import inspect
from retry_teacher_worker003_v4_20261023 import read_process

ART, EXP, execution = run.ART, run.EXP, run.execution
STATE = ART / "hydrus_repair_v2_run_20261029.json"


def observe(api):
    job = json.loads(STATE.read_text())
    row = read_with_deadline(lambda: inspect(job), 90)
    assert row["matches_latest_version"]
    job.update(observation=row, observed_at_jst=run.chain.now())
    execution.save(STATE, job)
    code, stdout, stderr, timeout = read_process(
        ["uv", "run", "kaggle", "kernels", "logs", "-f", job["kernel"]], 35
    )
    log = ART / "hydrus_diagnostic_v2_20261029.log"
    log.write_text(stdout)
    log.with_suffix(".stderr").write_text(stderr)
    job["log"] = {
        "path": str(log),
        "sha256": file_sha(log),
        "bytes": log.stat().st_size,
        "returncode": code,
        "reader_timeout": timeout,
    }
    if row["version_status"]["status"] == "COMPLETE":
        proof, sha = read_with_deadline(
            lambda: run.chain.repair.fetch_json(
                api,
                job["kernel"],
                2,
                "artifacts/hydrus_diagnostic/diagnostic.json",
                ART / "hydrus_repair_v2_output_20261029",
            ),
            90,
        )
        job.update(phase="complete", proof=proof, proof_sha256=sha)
    execution.save(STATE, job)
    print(
        json.dumps(
            {
                "at_jst": job["observed_at_jst"],
                "state": row["version_status"],
                "log": job["log"],
                "proof_sha256": job.get("proof_sha256"),
            }
        ),
        flush=True,
    )
    for line in stdout.splitlines()[-5:]:
        print(line[:1000])


def launch(api):
    assert not STATE.exists(), "Dispatch already attempted; never push again"
    preparation = json.loads((ART / "hydrus_repair_preparation_20261029.json").read_text())
    assert file_sha(EXP / f"{EXP.name}_hydrus_diagnostic.py") == preparation["source_sha256"]
    assert "495 passed" in Path("/tmp/exp005_test_hydrus_repair_20261029.log").read_text()
    assert "All checks passed" in Path("/tmp/exp005_check_hydrus_repair_20261029.log").read_text()
    target = {
        "kind": "hydrus_diagnostic",
        "kernel": "kentookumura/exp005-hydrus-diagnostic",
        "version": 1,
    }
    before = read_with_deadline(lambda: inspect(target), 90)
    assert before["matches_latest_version"] and before["version_status"]["status"] == "COMPLETE"
    metadata = run.chain.prepare("hydrus_diagnostic")
    assert metadata["kernel_sources"] == preparation["runtime"]["kernel_sources"]
    job = {
        "kind": "hydrus_diagnostic",
        "kernel": metadata["id"],
        "version": 2,
        "phase": "dispatching",
        "at_jst": run.chain.now(),
        "authorization": "2026-10-29 user: Hydrus診断v2を1回実行する（推奨）",
        "prior_version": before,
        "metadata": metadata,
        "source_sha256": preparation["source_sha256"],
        "config_sha256": preparation["config_sha256"],
        "package_sha256": file_sha(EXP / "kaggle/hydrus_diagnostic" / metadata["code_file"]),
        "further_retry_authorized": False,
    }
    execution.save(STATE, job)
    with (EXP / "SESSION_NOTES.md").open("a") as stream:
        stream.write(
            "\n- " + job["at_jst"] + " ユーザーがHydrus診断v2を1回明示承認。"
            "v1 COMPLETE・最新version一致、495件のテストと静的検査を確認。"
            "送信metadataはCPU・internet無効、GPU quota確認は対象外。"
            "テストコマンドと元の採点関数を保持して3課題を検証する。\n"
        )
    pushed = execution.make("push-kaggle-notebook", "NOTEBOOK=hydrus_diagnostic")
    found = re.search(r"Kernel version (\d+) successfully pushed", pushed.stdout)
    assert found and int(found[1]) == 2, "Uncertain dispatch; do not repeat"
    job.update(phase="running", pushed_at_jst=run.chain.now())
    execution.save(STATE, job)
    read_with_deadline(
        lambda: execution.verify_remote_metadata("hydrus_diagnostic", metadata, 2), 90
    )
    job["remote_metadata_verified"] = True
    execution.save(STATE, job)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["launch", "observe"])
    args = parser.parse_args()
    api = KaggleApi()
    api.authenticate()
    if args.action == "launch":
        with execution.execution_lock(ART / "execution.lock"):
            launch(api)
    observe(api)


if __name__ == "__main__":
    main()
