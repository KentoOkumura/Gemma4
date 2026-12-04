"""Dispatch only the newly authorized verification/diagnostic notebooks, once each."""

# ruff: noqa: I001
import argparse
import json
import os
import re
from pathlib import Path

from kaggle.api.kaggle_api_extended import KaggleApi

import run_corpus_four_20261025 as run
from api_deadline import read_with_deadline
from data_pipeline import file_sha
from inspect_output_inventory import inspect
from retry_teacher_worker003_v4_20261023 import read_process

ART, EXP = run.ART, run.EXP
chain, execution = run.old.chain, run.old.chain.repair.execution


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "kind",
        choices=[
            "corpus_verify_round5",
            "corpus_verify_round6",
            "corpus_verify_round7",
            "corpus_verify_hydrus",
            "hydrus_diagnostic",
        ],
    )
    parser.add_argument("--launch", action="store_true")
    args = parser.parse_args()
    date = {
        "corpus_verify_round6": "20261029",
        "corpus_verify_round7": "20261030",
        "corpus_verify_hydrus": "20261030",
    }.get(args.kind, "20261026")
    latest_audit = args.kind in {
        "corpus_verify_round6",
        "corpus_verify_round7",
        "corpus_verify_hydrus",
    }
    path = ART / f"{args.kind}_run_{date}.json"
    api = KaggleApi()
    api.authenticate()
    if args.launch:
        with execution.execution_lock(ART / "execution.lock"):
            assert not path.exists(), "Prior attempt exists; inspect, never retry"
            if latest_audit:
                plan = json.loads((ART / f"{args.kind}_plan_{date}.json").read_text())
                for source in plan["sources"]:
                    source = {**source, "kind": source["name"]}
                    prior = read_with_deadline(lambda source=source: inspect(source), 90)
                    assert prior["matches_latest_version"]
                    assert prior["version_status"]["status"] == "COMPLETE"
            metadata = chain.prepare(args.kind)
            if args.kind == "corpus_verify_hydrus":
                checked = json.loads(
                    (ART / "hydrus_verification_package_checked_20261030.json").read_text()
                )
                package = EXP / "kaggle" / args.kind
                assert checked["all_embedded_files_verified"] and checked["notebook_matches_source"]
                assert file_sha(package / metadata["code_file"]) == checked["package_sha256"]
                assert file_sha(package / "kernel-metadata.json") == checked["metadata_sha256"]
                for target in ("check-exp", "test-exp", "validate-exp"):
                    check = checked["tests"][target]
                    assert check["passed"] and file_sha(Path(check["path"])) == check["sha256"]
            if latest_audit:
                assert not metadata["enable_gpu"] and not metadata["enable_internet"]
                assert not metadata.get("machine_shape")
                with (EXP / "SESSION_NOTES.md").open("a") as stream:
                    stream.write(
                        "\n- "
                        + chain.now()
                        + f" 新{len(plan['sources'])}本の全ファイル検証: {args.kind}初回v1。"
                        "保存元はversion指定でCOMPLETE、最新version一致。送信metadataはCPU・internet無効。"
                        "GPU quota確認はCPUのため対象外。"
                        "保存済み元出力を維持して1回だけpushする。\n"
                    )
            chain.repair.ensure_new_kernel(api, metadata)
            job = {
                "kind": args.kind,
                "kernel": metadata["id"],
                "version": 1,
                "authorization": (
                    plan["authorization"]
                    if latest_audit
                    else "2026-10-26 user: 新出力の全ファイル検証と005の原因調査を進めてください"
                ),
                "phase": "dispatching",
                "launcher_pid": os.getpid(),
                "at_jst": chain.now(),
                "metadata": metadata,
                "source_sha256": file_sha(EXP / f"{EXP.name}_{args.kind}.py"),
                "package_sha256": file_sha(EXP / "kaggle" / args.kind / metadata["code_file"]),
                "further_retry_authorized": False,
            }
            execution.save(path, job)
            result = execution.make("push-kaggle-notebook", "NOTEBOOK=" + args.kind)
            matched = re.search(r"Kernel version (\d+) successfully pushed", result.stdout)
            assert matched and int(matched[1]) == 1, "Uncertain dispatch; never repeat"
            job.update(phase="running", pushed_at_jst=chain.now())
            execution.save(path, job)
            read_with_deadline(lambda: execution.verify_remote_metadata(args.kind, metadata, 1), 90)
            job["remote_metadata_verified"] = True
            execution.save(path, job)
    job = json.loads(path.read_text())
    observation = read_with_deadline(lambda: inspect(job), 90)
    assert observation["matches_latest_version"]
    job.update(observation=observation, observed_at_jst=chain.now())
    execution.save(path, job)
    print(
        json.dumps(
            {
                "kind": args.kind,
                "at_jst": job["observed_at_jst"],
                "status": observation["version_status"],
            }
        ),
        flush=True,
    )
    code, stdout, stderr, timeout = read_process(
        ["uv", "run", "kaggle", "kernels", "logs", "-f", job["kernel"]], 35
    )
    log = ART / f"{args.kind}_v{job['version']}_{date}.log"
    log.write_text(stdout)
    log.with_suffix(".stderr").write_text(stderr)
    job["log"] = {
        "path": str(log),
        "sha256": file_sha(log),
        "reader_returncode": code,
        "timeout": timeout,
    }
    execution.save(path, job)
    events = []
    for line in stdout.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict) and event.get("stage"):
            events.append(event)
    if events:
        for event in events[-12:]:
            print(
                json.dumps(
                    {
                        k: v
                        for k, v in event.items()
                        if k not in {"task_ids", "files"} or not isinstance(v, (dict, list))
                    }
                )
            )
    else:
        print(stdout[-2500:])
    if observation["version_status"]["status"] == "COMPLETE":
        name = (
            "artifacts/output_verification/verification.json"
            if args.kind.startswith("corpus_verify_")
            else "artifacts/hydrus_diagnostic/diagnostic.json"
        )
        proof, sha = read_with_deadline(
            lambda: chain.repair.fetch_json(
                api, job["kernel"], job["version"], name, ART / f"{args.kind}_output_{date}"
            ),
            90,
        )
        job.update(phase="complete", proof=proof, proof_sha256=sha)
        execution.save(path, job)
        print(
            json.dumps(
                {
                    "proof_sha256": sha,
                    "summary": {k: v for k, v in proof.items() if not isinstance(v, (dict, list))},
                }
            )
        )


if __name__ == "__main__":
    main()
