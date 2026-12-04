"""Dispatch the authorized CPU rebuild once and retrieve only small proof files."""

import argparse
import ast
import base64
import hashlib
import io
import json
import os
import re
import subprocess
import zipfile
from datetime import datetime
from zoneinfo import ZoneInfo

import build_corpus_repair_20261102 as setup
from api_deadline import read_with_deadline
from data_pipeline import digest, file_sha, save_json
from inspect_output_inventory import inspect
from kaggle.api.kaggle_api_extended import KaggleApi
from run_environment_repair import ensure_new_kernel, fetch_json

EXP, ART, ROOT, KIND, execution = setup.EXP, setup.ART, setup.ROOT, setup.KIND, setup.execution
STATE = ART / "run.json"
PACKAGE = EXP / "kaggle" / KIND


def load(path):
    return json.loads(path.read_text())


def now():
    return datetime.now(ZoneInfo("Asia/Tokyo")).isoformat()


def note(message, current=True):
    path = EXP / "SESSION_NOTES.md"
    text = path.read_text()
    text = text.replace("## コマンドログ\n\n", "## コマンドログ\n\n- " + message + "\n\n", 1)
    if current:
        start, stop = text.index("## 現在の作業\n"), text.index("## コマンドログ\n")
        text = text[:start] + "## 現在の作業\n\n- " + message + "\n\n" + text[stop:]
    path.write_text(text)


def verify_package():
    execution.command(
        [
            "uv",
            "run",
            "python",
            "scripts/validate_kaggle_metadata.py",
            "--package-dir",
            str(PACKAGE),
        ]
    )
    plan, prepared = load(setup.PLAN), load(ART / "prepared.json")
    assert prepared["plan_sha256"] == digest(plan)
    assert prepared["source_sha256"] == file_sha(setup.SOURCE)
    assert prepared["config_sha256"] == file_sha(setup.ASSET)
    assert all(file_sha(ROOT / p) == sha for p, sha in prepared["protected_files"].items())
    assert all(file_sha(EXP / p) == sha for p, sha in plan["implementation_sha256"].items())
    metadata = load(PACKAGE / "kernel-metadata.json")
    assert metadata["id"] == "kentookumura/exp005-corpus-label-repair"
    assert metadata["is_private"] and metadata["enable_internet"]
    assert not metadata["enable_gpu"] and not metadata["enable_tpu"]
    assert metadata.get("machine_shape") is None
    assert metadata["kernel_sources"] == [plan["source"]["kernel"]]
    assert metadata["dataset_sources"] == [plan["tokenizer"]["dataset"]]
    assert metadata["model_sources"] == []
    body = load(PACKAGE / metadata["code_file"])
    assert body["cells"][1:] == load(setup.SOURCE.with_suffix(".ipynb"))["cells"]
    constants = {
        n.targets[0].id: ast.literal_eval(n.value)
        for n in ast.parse("".join(body["cells"][0]["source"])).body
        if isinstance(n, ast.Assign)
        and isinstance(n.targets[0], ast.Name)
        and n.targets[0].id in {"_KAGGLE_SUPPORT_ZIP_B64", "_KAGGLE_SUPPORT_MANIFEST"}
    }
    with zipfile.ZipFile(io.BytesIO(base64.b64decode(constants["_KAGGLE_SUPPORT_ZIP_B64"]))) as z:
        assert set(z.namelist()) == set(constants["_KAGGLE_SUPPORT_MANIFEST"])
        for name, expected in constants["_KAGGLE_SUPPORT_MANIFEST"].items():
            raw = z.read(name)
            assert (
                len(raw) == expected["bytes"]
                and hashlib.sha256(raw).hexdigest() == expected["sha256"]
            )
        assert z.read("config.yaml") == setup.ASSET.read_bytes()
    return metadata, {
        "package_sha256": file_sha(PACKAGE / metadata["code_file"]),
        "metadata_sha256": file_sha(PACKAGE / "kernel-metadata.json"),
        "embedded_files_verified": len(constants["_KAGGLE_SUPPORT_MANIFEST"]),
    }


def retry_v2_status():
    previous = load(STATE)
    assert previous["version"] == 1 and previous["phase"] == "stopped_retry_not_authorized"
    observed = read_with_deadline(lambda: inspect(previous), 90)
    assert observed["matches_latest_version"]
    assert observed["version_status"]["status"] == "ERROR"
    return observed


def preflight(api, retry_v2=False):
    if retry_v2:
        previous = retry_v2_status()
    else:
        assert not STATE.exists(), "Already dispatched; observe instead"
    metadata, package = verify_package()
    plan = load(setup.PLAN)
    source = read_with_deadline(
        lambda: inspect({**plan["source"], "kind": "corpus_training_input"}), 90
    )
    assert source["matches_latest_version"] and source["version_status"]["status"] == "COMPLETE"
    if not retry_v2:
        read_with_deadline(lambda: ensure_new_kernel(api, metadata), 90)
    result = {
        "at_jst": now(),
        "plan_sha256": digest(plan),
        "source": source,
        "new_kernel_checked": not retry_v2,
        "previous_version": previous if retry_v2 else None,
        "intended_version": 2 if retry_v2 else 1,
        "metadata": metadata,
        "package": package,
        "resource": "CPU",
        "gpu_quota": "not_applicable",
        "training_runs": 0,
    }
    save_json(ART / ("v2-preflight.json" if retry_v2 else "preflight.json"), result)
    print(
        json.dumps(
            {
                "source_complete": True,
                "intended_version": result["intended_version"],
                "resource": "CPU",
            }
        )
    )


def launch(api, retry_authorization=None):
    retry_v2 = retry_authorization is not None
    version = 2 if retry_v2 else 1
    with execution.execution_lock(EXP / "artifacts/execution.lock"):
        if retry_v2:
            assert retry_authorization.strip(), "Explicit new user approval is required"
            retry_v2_status()
        else:
            assert not STATE.exists(), "Prior attempt exists; never retry"
        plan = load(setup.PLAN)
        metadata, package = verify_package()
        pre = load(ART / ("v2-preflight.json" if retry_v2 else "preflight.json"))
        assert pre["plan_sha256"] == digest(plan) and pre["package"] == package
        local = load(ART / "local_check.json")
        assert local["actual_tokenizer_cases"] == 12 and local["saved_sample_rows"] == 5
        if retry_v2:
            assert local["transport"]["verified_file_count"] == 8
            assert len(local["remote_dataset_v1_inventory"]) == 10
        for target, marker in (
            ("check-exp", "files already formatted"),
            ("test-exp", " passed"),
            ("validate-exp", "experiment validation passed (strict)"),
        ):
            log = (ART / (("v2-" if retry_v2 else "") + target + ".log")).read_text()
            assert (
                marker in log
                and "FAILED" not in log
                and " failed" not in log
                and "Traceback" not in log
            )
        if not retry_v2:
            read_with_deadline(lambda: ensure_new_kernel(api, metadata), 90)
        job = {
            "kind": KIND,
            "kernel": metadata["id"],
            "version": version,
            "phase": "dispatching",
            "authorization": retry_authorization if retry_v2 else plan["authorization"],
            "plan_sha256": digest(plan),
            "metadata": metadata,
            "package": package,
            "at_jst": now(),
            "launcher_pid": os.getpid(),
            "additional_retry_authorized": False,
            "training_started": False,
        }
        save_json(STATE, job)
        note(
            f"{now()} 教師2,148例の再構築・全件検証をCPU Notebook v{version}で1回実行。"
            "private、internet有効（固定tokenizerライブラリ導入用）、GPU/TPU・model入力なし。"
            "統合出力v1のCOMPLETEと送信内容を確認。GPU quotaは対象外。"
            "課題・分割・履歴・編集を保持し、"
            "読込・修復・再保存を全件照合する。学習は行わない。"
            " [再構築実行](artifacts/corpus_repair_20261102/run.json)"
        )
        result = execution.make("push-kaggle-notebook", "NOTEBOOK=" + KIND)
        match = re.search(r"Kernel version (\d+) successfully pushed", result.stdout)
        assert match and int(match[1]) == version, "Uncertain dispatch; never retry"
        job.update(phase="running", pushed_at_jst=now())
        save_json(STATE, job)
        execution.record({"repairs.corpus_rebuild_20261102": job}, status="running")
        read_with_deadline(lambda: execution.verify_remote_metadata(KIND, metadata, version), 90)
        job["remote_metadata_verified"] = True
        save_json(STATE, job)


def observe(api):
    job = load(STATE)
    observation = read_with_deadline(lambda: inspect(job), 90)
    assert observation["matches_latest_version"], "A different version exists"
    job.update(observation=observation, observed_at_jst=now())
    save_json(STATE, job)
    log_path = ART / f"v{job['version']}.log"
    with log_path.open("w") as log, (ART / f"v{job['version']}.stderr").open("w") as err:
        proc = subprocess.Popen(
            ["uv", "run", "kaggle", "kernels", "logs", "-f", job["kernel"]],
            stdout=log,
            stderr=err,
            env=execution.ENV,
        )
        try:
            proc.wait(timeout=25)
        except subprocess.TimeoutExpired:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
    status = observation["version_status"]["status"]
    if status == "COMPLETE":
        files = {}
        for name in (
            "artifacts/corpus_repair_verification.json",
            "artifacts/training_corpus/input_manifest.json",
            "artifacts/training_corpus/training_input_validation.json",
        ):
            value, sha = read_with_deadline(
                lambda name=name: fetch_json(
                    api, job["kernel"], job["version"], name, ART / "output"
                ),
                90,
            )
            files[name] = {"sha256": sha, "value": value}
        proof = files["artifacts/corpus_repair_verification.json"]["value"]
        manifest = files["artifacts/training_corpus/input_manifest.json"]
        validation = files["artifacts/training_corpus/training_input_validation.json"]
        plan = load(setup.PLAN)
        assert proof["plan_sha256"] == digest(plan) == job["plan_sha256"]
        assert proof["all_files_verified"] and proof["all_examples_verified"]
        assert proof["teacher_examples"] == 2148 and proof["example_counts"] == {
            "train": 2047,
            "dev": 101,
        }
        assert proof["example_task_counts"] == {"train": 448, "dev": 27}
        assert (
            proof["membership_order_split_context_and_edits_preserved"]
            and proof["excluded_examples"] == 0
        )
        assert proof["manifest_sha256"] == manifest["sha256"]
        assert proof["original_manifest_sha256"] == plan["source"]["manifest_sha256"]
        assert manifest["value"]["files"]["training_input_validation.json"] == validation["sha256"]
        assert (
            proof["row_verification_sha256"] == manifest["value"]["files"]["row_verification.json"]
        )
        job.update(phase="verified", proof=proof, files={k: v["sha256"] for k, v in files.items()})
        save_json(STATE, job)
        execution.record({"repairs.corpus_rebuild_20261102": job}, status="debug_completed")
    elif status in {"ERROR", "CANCEL_ACKNOWLEDGED"}:
        job["phase"] = "stopped_retry_not_authorized"
        save_json(STATE, job)
        execution.record({"repairs.corpus_rebuild_20261102": job}, status="failed")
    print(
        json.dumps(
            {
                "at_jst": now(),
                "phase": job["phase"],
                "status": status,
                "log_tail": log_path.read_text()[-3000:],
            }
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "action", choices=["preflight", "launch", "observe", "preflight-v2", "launch-v2"]
    )
    parser.add_argument("--authorization", help="New user approval for exactly one v2 retry")
    args = parser.parse_args()
    if args.action == "launch-v2" and not args.authorization:
        parser.error("launch-v2 requires explicit new user approval via --authorization")
    if args.action != "launch-v2" and args.authorization:
        parser.error("--authorization is only valid with launch-v2")
    api = KaggleApi()
    api.authenticate()
    if args.action in {"preflight", "preflight-v2"}:
        preflight(api, retry_v2=args.action == "preflight-v2")
    elif args.action in {"launch", "launch-v2"}:
        launch(api, retry_authorization=args.authorization)
    else:
        observe(api)
