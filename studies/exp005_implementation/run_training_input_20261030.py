"""One authorized CPU corpus assembly; inspect fixed source versions before dispatch."""

# ruff: noqa: I001
import argparse
import ast
import base64
import hashlib
import io
import json
import os
import re
import zipfile
from pathlib import Path

from kaggle.api.kaggle_api_extended import KaggleApi

import build_training_input_20261030 as setup
import run_audits_20261026 as runner
from api_deadline import read_with_deadline
from data_pipeline import digest, file_sha
from inspect_output_inventory import inspect
from retry_teacher_worker003_v4_20261023 import read_process

EXP, ART, KIND, execution = setup.EXP, setup.ART, setup.KIND, setup.execution
STATE = ART / "training_input_run_20261030.json"
PREFLIGHT = ART / "training_input_preflight_20261030.json"


def verify_prepared():
    plan = json.loads(setup.PLAN.read_text())
    assert setup.build_plan() == plan
    prepared = json.loads(setup.PREPARED.read_text())
    assert digest(plan) == prepared["plan_sha256"]
    assert all(file_sha(Path(p)) == h for p, h in prepared["protected_files"].items())
    assert file_sha(EXP / f"{EXP.name}_{KIND}.py") == prepared["source_sha256"]
    assert (
        file_sha(EXP / "assets/corpus_training_input_config_20261030.yaml")
        == prepared["config_sha256"]
    )
    return plan


def check_package(metadata):
    package = EXP / "kaggle" / KIND
    path = package / metadata["code_file"]
    body = json.loads(path.read_text())
    canonical = EXP / f"{EXP.name}_{KIND}.ipynb"
    assert body["cells"][1:] == json.loads(canonical.read_text())["cells"]
    constants = {
        n.targets[0].id: ast.literal_eval(n.value)
        for n in ast.parse("".join(body["cells"][0]["source"])).body
        if isinstance(n, ast.Assign)
        and isinstance(n.targets[0], ast.Name)
        and n.targets[0].id in {"_KAGGLE_SUPPORT_ZIP_B64", "_KAGGLE_SUPPORT_MANIFEST"}
    }
    support = constants["_KAGGLE_SUPPORT_MANIFEST"]
    with zipfile.ZipFile(io.BytesIO(base64.b64decode(constants["_KAGGLE_SUPPORT_ZIP_B64"]))) as z:
        assert set(z.namelist()) == set(support)
        for name, expected in support.items():
            raw = z.read(name)
            assert (
                len(raw) == expected["bytes"]
                and hashlib.sha256(raw).hexdigest() == expected["sha256"]
            )
        assert (
            z.read("config.yaml")
            == (EXP / "assets/corpus_training_input_config_20261030.yaml").read_bytes()
        )
    proof = {
        "package_sha256": file_sha(path),
        "metadata_sha256": file_sha(package / "kernel-metadata.json"),
        "embedded_files_verified": len(support),
        "all_embedded_files_verified": True,
    }
    execution.save(ART / "training_input_package_checked_20261030.json", proof)
    return proof


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["preflight", "launch", "observe"])
    args = parser.parse_args()
    api = KaggleApi()
    api.authenticate()
    if args.action == "preflight":
        plan = verify_prepared()
        result = {"at_jst": runner.chain.now(), "plan_sha256": digest(plan), "sources": []}
        for spec in plan["sources"]:
            observed = read_with_deadline(
                lambda spec=spec: inspect({**spec, "kind": spec["name"]}), 90
            )
            assert observed["matches_latest_version"]
            assert observed["version_status"]["status"] == "COMPLETE"
            result["sources"].append(observed)
            execution.save(PREFLIGHT, result)
            print(
                json.dumps(
                    {"source": spec["name"], "version": spec["version"], "status": "COMPLETE"}
                ),
                flush=True,
            )
        result.update(all_sources_complete=True, finished_at_jst=runner.chain.now())
        execution.save(PREFLIGHT, result)
        return
    if args.action == "launch":
        with execution.execution_lock(ART / "execution.lock"):
            assert not STATE.exists(), "Prior attempt exists; never retry"
            plan = verify_prepared()
            preflight = json.loads(PREFLIGHT.read_text())
            assert preflight["all_sources_complete"] and preflight["plan_sha256"] == digest(plan)
            assert len(preflight["sources"]) == len(plan["sources"])
            for target in ("check-exp", "test-exp", "validate-exp"):
                text = (ART / f"training_input_{target}_20261030.log").read_text()
                assert text.strip() and "FAILED" not in text and "Traceback" not in text
                if target == "test-exp":
                    assert re.search(r"\b\d+ passed", text) and " failed" not in text
                elif target == "check-exp":
                    assert "files already formatted" in text
                else:
                    assert "experiment validation passed (strict)" in text
            metadata = runner.chain.prepare(KIND)
            assert metadata["kernel_sources"] == [s["kernel"] for s in plan["sources"]]
            assert metadata["model_sources"] == [] and metadata["dataset_sources"] == []
            package = check_package(metadata)
            read_with_deadline(lambda: runner.chain.repair.ensure_new_kernel(api, metadata), 90)
            job = {
                "kind": KIND,
                "kernel": metadata["id"],
                "version": 1,
                "phase": "dispatching",
                "launcher_pid": os.getpid(),
                "authorization": plan["authorization"],
                "plan_sha256": digest(plan),
                "metadata": metadata,
                "package": package,
                "at_jst": runner.chain.now(),
                "additional_retry_authorized": False,
                "automation_status": "PAUSED",
            }
            execution.save(STATE, job)
            with (EXP / "SESSION_NOTES.md").open("a") as stream:
                stream.write(
                    f"\n- {job['at_jst']} 教師統合CPU Notebook初回v1を1回実行。"
                    "13保存元のversion指定COMPLETEを確認。GPU/TPU/internet無効、"
                    "model入力なし。CPUのためGPU quota確認は対象外。\n"
                )
            result = execution.make("push-kaggle-notebook", "NOTEBOOK=" + KIND)
            match = re.search(r"Kernel version (\d+) successfully pushed", result.stdout)
            assert match and int(match[1]) == 1, "Uncertain dispatch; never retry"
            job.update(phase="running", pushed_at_jst=runner.chain.now())
            execution.save(STATE, job)
            read_with_deadline(lambda: execution.verify_remote_metadata(KIND, metadata, 1), 90)
            job["remote_metadata_verified"] = True
            execution.save(STATE, job)
    job = json.loads(STATE.read_text())
    observed = read_with_deadline(lambda: inspect(job), 90)
    assert observed["matches_latest_version"]
    job.update(observation=observed, observed_at_jst=runner.chain.now())
    code, stdout, stderr, timeout = read_process(
        ["uv", "run", "kaggle", "kernels", "logs", "-f", job["kernel"]], 35
    )
    path = ART / "corpus_training_input_v1_20261030.log"
    path.write_text(stdout)
    path.with_suffix(".stderr").write_text(stderr)
    job["log"] = {
        "path": str(path),
        "sha256": file_sha(path),
        "returncode": code,
        "timeout": timeout,
    }
    if observed["version_status"]["status"] == "COMPLETE":
        name = "artifacts/training_input_verification.json"
        proof, sha = read_with_deadline(
            lambda: runner.chain.repair.fetch_json(
                api, job["kernel"], 1, name, ART / "training_input_output_20261030"
            ),
            90,
        )
        assert proof["plan_sha256"] == job["plan_sha256"] and proof["all_files_verified"]
        assert proof["processed_issues"] == 5219 and proof["teacher_examples"] == 2148
        job.update(phase="complete", proof=proof, proof_sha256=sha)
    elif observed["version_status"]["status"] in {"ERROR", "CANCEL_ACKNOWLEDGED"}:
        job["phase"] = "stopped_retry_not_authorized"
    execution.save(STATE, job)
    print(
        json.dumps(
            {
                "phase": job["phase"],
                "observed_at_jst": job["observed_at_jst"],
                "status": observed["version_status"],
                "log_tail": stdout[-2500:],
                "proof_sha256": job.get("proof_sha256"),
            }
        ),
        flush=True,
    )


if __name__ == "__main__":
    main()
