"""One authorized SDK repair retry; state is written before the only push."""

import argparse
import ast
import base64
import io
import json
import os
import re
import zipfile

import retry_training_v3_20261030 as previous
import run_training_20261030 as first
from kaggle.api.kaggle_api_extended import KaggleApi

ART, EXP = first.ART, first.EXP
execution, load, sha, now = first.execution, first.load, first.sha, first.now
STATE = ART / "training_v4_run_20261030.json"
PLAN = ART / "training_v4_preflight_20261030.json"
REPAIR = ART / "boto_compatibility_review_20261030"
AUTHORIZATION = "2026-10-30 user: 修正して再実行してください（依存修正版学習v4を1回）"


def prior_terminal():
    job = load(ART / "training_v3_run_20261030.json")
    observed = first.read_with_deadline(lambda: first.inspect(job), 90)
    assert observed["matches_latest_version"] and observed["latest_version"] == 3
    assert observed["version_status"]["status"] == "ERROR"
    return job, observed


def prepare():
    assert not PLAN.exists() and not STATE.exists(), "Preparation already exists"
    job, observation = prior_terminal()
    config = execution.config()
    before = first.yaml.safe_load((REPAIR / "before_config.yaml").read_text())
    inspection = load(REPAIR / "evidence.json")
    supplement = config["training"]["dependency_supplement"]
    expected = json.loads(json.dumps(before))
    expected["training"]["dependency_supplement"] = supplement
    expected["runtime"]["kaggle"]["train"]["bootstrap_files"].extend(
        e["file"] for e in supplement["wheels"].values()
    )
    assert config == expected, "Unexpected training configuration change"
    assert supplement["required_versions"] == inspection["required_versions"]
    for name, entry in supplement["wheels"].items():
        assert all(inspection["wheels"][name][k] == v for k, v in entry.items())
        assert sha(EXP / entry["file"]) == entry["sha256"]
    api = KaggleApi()
    api.authenticate()
    pages = first.read_with_deadline(
        lambda: api.competition_list_pages("gemma-4-developer-agent"), 90
    )
    guidance = next(p.content for p in pages if "accelerator" in p.name.lower())
    assert "twice" in guidance.lower() and "l4x4" in guidance.lower()
    raw = (ART / "training_v4_gpu_quota_20261030.json").read_text()
    quota = json.loads(raw[raw.index("[") :])
    source = first.read_with_deadline(
        lambda: first.inspect(
            dict(
                kind="corpus_training_input",
                kernel=config["training"]["corpus_input"]["kernel"],
                version=1,
            )
        ),
        90,
    )
    assert source["matches_latest_version"] and source["version_status"]["status"] == "COMPLETE"
    rows = first.read_with_deadline(
        lambda: api.dataset_list(mine=True, search="exp005-training-wheels"), 90
    )
    wheel_row = next(r for r in rows if r and r.ref == "kentookumura/exp005-training-wheels")
    assert wheel_row.is_private and wheel_row.current_version_number == 1
    wheel_status = first.read_with_deadline(lambda: api.dataset_status(wheel_row.ref), 90)
    assert wheel_status == "ready"
    config["runtime"]["gpu_session_limit_seconds"] = execution.quota_seconds(
        quota,
        2,
        config["runtime"]["notebook_time_limit_hours"] * 3600,
        config["training"]["deadline_margin_minutes"] * 60,
    )
    execution.write_config(config)
    checks = {}
    for name in ("test-exp", "check-exp", "validate-exp", "sdk_smoke"):
        path = ART / f"boto_repair_{name}_20261030.log"
        text = path.read_text()
        if name == "test-exp":
            assert re.search(r"\d+ passed", text) and " failed" not in text and "ERROR" not in text
        elif name == "check-exp":
            assert "All checks passed!" in text and "files already formatted" in text
        elif name == "validate-exp":
            assert "experiment validation passed (strict)" in text
        else:
            assert load(REPAIR / "real_sdk_import.json")["result"]["real_sdk_imports"]
        checks[name] = dict(path=str(path), sha256=sha(path))
    proof = dict(
        at_jst=now(),
        authorization=AUTHORIZATION,
        previous_version=observation,
        kernel=job["kernel"],
        version=4,
        quota=quota,
        multiplier=2,
        official_guidance=guidance,
        official_guidance_url="https://www.kaggle.com/competitions/gemma-4-developer-agent/overview/upgraded-accelerators",
        gpu_session_limit_seconds=config["runtime"]["gpu_session_limit_seconds"],
        config_sha256=sha(EXP / "config.yaml"),
        source_sha256=sha(first.SOURCE),
        notebook_sha256=sha(first.SOURCE.with_suffix(".ipynb")),
        source_input=source,
        wheels_version=1,
        wheels_status=wheel_status,
        dependency_supplement=supplement,
        checks=checks,
        test_selection=(
            "supplement or accelerate_repair or bnb or fresh_process or process_receipt "
            "or notebook_parent or fresh_worker or partial_training"
        ),
        full_test_attempt=dict(
            path=str(ART / "boto_repair_full_test_attempt_20261030.log"),
            outcome="Interrupted after 208 passing tests to restrict validation to affected code",
            sha256=sha(ART / "boto_repair_full_test_attempt_20261030.log"),
        ),
        real_sdk_import=load(REPAIR / "real_sdk_import.json"),
        active_variants=1,
        model_configs=1,
        training_runs=1,
        folds=1,
        cross_validation=False,
        booster_count=0,
        control_retraining=False,
        training_examples=2047,
        dev_examples=101,
        further_retry_authorized=False,
    )
    execution.save(PLAN, proof)
    gpu = next(q for q in quota if q["resource"] == "GPU")
    message = (
        f"{now()} 修正と学習v4を1回実行する承認。新規学習1条件・model/config各1・"
        "固定train/dev分割1回（CVなし）・booster 0・対照再学習なし。"
        f"GPU残量{gpu['remaining']}、refreshAt={gpu['refreshAt']}（API表記）、公式倍率2、"
        f"期限上限{proof['gpu_session_limit_seconds']}秒。"
        "boto3/s3transferの固定wheel追加だけで学習条件は維持。"
        " [v4送信前確認](artifacts/training_v4_preflight_20261030.json)"
    )
    path = EXP / "SESSION_NOTES.md"
    path.write_text(
        path.read_text().replace(
            "## コマンドログ\n\n", "## コマンドログ\n\n- " + message + "\n\n", 1
        )
    )
    print(message)


def verify_package():
    plan = load(PLAN)
    for path, key in (
        (EXP / "config.yaml", "config_sha256"),
        (first.SOURCE, "source_sha256"),
        (first.SOURCE.with_suffix(".ipynb"), "notebook_sha256"),
    ):
        assert sha(path) == plan[key]
    for check in plan["checks"].values():
        assert sha(check["path"]) == check["sha256"]
    metadata = load(first.PACKAGE / "kernel-metadata.json")
    assert metadata == load(ART / "training_v3_run_20261030.json")["metadata"]
    notebook = load(first.PACKAGE / metadata["code_file"])
    assert notebook["cells"][1:] == load(first.SOURCE.with_suffix(".ipynb"))["cells"]
    constants = {
        n.targets[0].id: ast.literal_eval(n.value)
        for n in ast.parse("".join(notebook["cells"][0]["source"])).body
        if isinstance(n, ast.Assign)
        and isinstance(n.targets[0], ast.Name)
        and n.targets[0].id in {"_KAGGLE_SUPPORT_ZIP_B64", "_KAGGLE_SUPPORT_MANIFEST"}
    }
    expected = {"config.yaml", "project.yml", first.SOURCE.name} | {
        e["file"] for e in plan["dependency_supplement"]["wheels"].values()
    }
    with zipfile.ZipFile(io.BytesIO(base64.b64decode(constants["_KAGGLE_SUPPORT_ZIP_B64"]))) as z:
        assert set(z.namelist()) == expected == set(constants["_KAGGLE_SUPPORT_MANIFEST"])
        for name, entry in constants["_KAGGLE_SUPPORT_MANIFEST"].items():
            raw = z.read(name)
            assert (
                len(raw) == entry["bytes"]
                and first.hashlib.sha256(raw).hexdigest() == entry["sha256"]
            )
            assert raw == (first.ROOT / name if name == "project.yml" else EXP / name).read_bytes()
    return metadata, dict(
        at_jst=now(),
        package_sha256=sha(first.PACKAGE / metadata["code_file"]),
        all_embedded_files_verified=True,
        embedded_files=sorted(expected),
    )


def launch():
    with execution.execution_lock(ART / "execution.lock"):
        assert not STATE.exists(), "v4 already attempted; never repeat"
        prior, observation = prior_terminal()
        metadata, proof = verify_package()
        first.read_with_deadline(
            lambda: execution.verify_remote_metadata("train", prior["metadata"], 3), 90
        )
        job = dict(
            at_jst=now(),
            kind="train",
            kernel=metadata["id"],
            version=4,
            phase="dispatching",
            launcher_pid=os.getpid(),
            authorization=AUTHORIZATION,
            metadata=metadata,
            package=proof,
            previous_version=observation,
            preflight=str(PLAN),
            further_retry_authorized=False,
            automation_status="PAUSED",
        )
        execution.save(STATE, job)
        try:
            pushed = execution.make("push-kaggle-notebook", "NOTEBOOK=train")
            match = re.search(r"Kernel version (\d+) successfully pushed", pushed.stdout)
            assert match and int(match[1]) == 4, "Unknown dispatch; inspect without repeating"
            job.update(phase="running", pushed_at_jst=now())
            execution.save(STATE, job)
            first.read_with_deadline(
                lambda: execution.verify_remote_metadata("train", metadata, 4), 90
            )
            job["remote_metadata_verified"] = True
            execution.save(STATE, job)
        except Exception as error:
            job.update(
                phase="dispatch_requires_inspection",
                error_type=type(error).__name__,
                error_detail=str(error)[-1200:],
            )
            execution.save(STATE, job)
            raise
    observe()


def observe():
    previous.STATE = STATE
    previous.observe()
    job = load(STATE)
    event = next(
        (
            e
            for e in job["startup_events"]
            if e["stage"] == "training_dependency_supplement_verified"
        ),
        None,
    )
    expected = load(PLAN)["dependency_supplement"]
    job["dependency_supplement_verified"] = bool(event) and event["supplement"] == dict(
        wheels=expected["wheels"], versions=expected["required_versions"]
    )
    execution.save(STATE, job)
    print(
        json.dumps(
            {
                k: job[k]
                for k in (
                    "version",
                    "phase",
                    "observed_at_jst",
                    "latest_stage",
                    "dependency_supplement_verified",
                    "accelerate_import_verified",
                    "tokenizer_verified",
                    "optimizer_progress_confirmed",
                )
            }
        )
    )


def record():
    job = load(STATE)
    terminal_failure = job["phase"] in {
        "failed_retry_not_authorized",
        "cancelled_retry_not_authorized",
    }
    log_text = first.Path(job["log"]["path"]).read_text()
    vision_error = "RuntimeError: operator torchvision::nms does not exist"
    if terminal_failure and vision_error in log_text:
        original_wheels = load(ART / "training_wheels_manifest_20261030.json")["files"]
        job["failure_analysis"] = dict(
            version=4,
            observed_at_jst=job["observed_at_jst"],
            category="environment",
            stage="verify_tokenizers_gemma4_config_import",
            exception=vision_error,
            wrapper_exception="ModuleNotFoundError: Could not import module 'Gemma4Config'",
            import_chain=[
                "transformers.AutoTokenizer",
                "transformers.models.gemma4.configuration_gemma4",
                "transformers.utils.type_validators",
                "transformers.video_utils",
                "transformers.image_utils",
                "torchvision._meta_registrations",
            ],
            torch_version="2.13.0",
            torchvision_version=None,
            torchvision_in_fixed_bundle=any(n.startswith("torchvision-") for n in original_wheels),
            dependency_supplement_verified=job["dependency_supplement_verified"],
            accelerate_import_verified=job["accelerate_import_verified"],
            tokenizer_verified=job["tokenizer_verified"],
            optimizer_progress_confirmed=job["optimizer_progress_confirmed"],
            log_sha256=sha(job["log"]["path"]),
            limits=(
                "SDK repair and Accelerate import succeeded on Kaggle. Torchvision is absent "
                "from the pinned wheel manifest but imported from the base site-packages. "
                "Its installed version and binary-loading cause remain unverified. "
                "No optimizer steps or model output."
            ),
            further_retry_authorized=False,
        )
    proc = first.Path(f"/proc/{job['launcher_pid']}")
    command = (proc / "cmdline").read_bytes() if proc.exists() else b""
    controller = b"retry_training_v4_20261030.py launch" in command.replace(b"\0", b" ")
    with (ART / "execution.lock").open("a+") as lock:
        try:
            first.fcntl.flock(lock, first.fcntl.LOCK_EX | first.fcntl.LOCK_NB)
        except BlockingIOError:
            lock_state = "held"
        else:
            lock_state = "free"
            first.fcntl.flock(lock, first.fcntl.LOCK_UN)
    job["local_process"] = dict(
        launcher_pid=job["launcher_pid"],
        pid_exists=proc.exists(),
        controller_running=controller,
        execution_lock=lock_state,
    )
    execution.save(STATE, job)
    execution.record(
        {
            "execution.training_v4_run_20261030": job,
            "execution.jobs.train.4": dict(
                kind="train",
                version=4,
                metadata=job["metadata"],
                outcome=job["phase"],
                at=job["pushed_at_jst"],
            ),
            "execution.runner": dict(
                process_id=job["launcher_pid"],
                state="running" if controller else "controller_finished",
                entrypoint=str(first.Path(__file__).resolve()),
                heartbeat=str(STATE),
            ),
            "execution.boto_compatibility_repair_20261030": load(PLAN),
            **(
                {
                    "kaggle.gpus": [
                        dict(name=g["name"], memory_total_mib=g["memory_mib"])
                        for g in job["measured_gpus"]
                    ],
                    "kaggle.resource": "NvidiaL4",
                }
                if job.get("measured_gpus")
                else {}
            ),
        },
        status="failed" if terminal_failure else "running",
    )
    message = (
        f"{now()} 学習v4観測。{job['pushed_at_jst']}に1回push。"
        f"version指定状態={job['observation']['version_status']['status']}、"
        f"SDK版・SHA・import確認={job['dependency_supplement_verified']}、"
        f"Accelerate読み込み={job['accelerate_import_verified']}、tokenizer照合={job['tokenizer_verified']}、"
        f"学習lossログ={job['optimizer_progress_confirmed']}。"
        " [v4実行証拠](artifacts/training_v4_run_20261030.json)"
    )
    if job.get("failure_analysis"):
        message += (
            " SDKの固定版・SHA・実importとAccelerate初期化はKaggleでも成功。"
            "続くGemma4Config/tokenizer初期化がtorchvision::nmsの演算子欠損で停止。"
            "torchvisionは固定bundleに含まれず元環境から読み込まれたが、版とbinary読込原因は未確認。"
            "学習stepと学習済みモデル出力はない。"
        )
    action = (
        "SDK修復はKaggleで確認済み。torchvisionの初期化失敗と元環境に残る依存の扱いを修復・検査する。追加pushは未承認。"
        if terminal_failure
        else "学習v4の入力検証・step/loss・保存出力を確認する。定期監視はPAUSED、追加pushはしない。"
    )
    for name, heading, history in (
        ("SESSION_NOTES.md", "次のアクション", "コマンドログ"),
        ("result.md", "次", "実行証拠"),
    ):
        path = EXP / name
        text = path.read_text()
        if name == "SESSION_NOTES.md":
            text = re.sub(
                r"(## 現在の作業\n).*?(?=\n## )",
                lambda m: m[1] + "\n- " + message + "\n",
                text,
                count=1,
                flags=re.S,
            )
        text = re.sub(
            rf"(## {heading}\n).*?(?=\n## |\Z)",
            lambda m: m[1] + "\n" + action + "\n",
            text,
            count=1,
            flags=re.S,
        )
        marker = f"## {history}\n\n"
        path.write_text(text.replace(marker, marker + "- " + message + "\n\n", 1))
    path = EXP / "README.md"
    text = re.sub(
        r"^- 次:.*$",
        "- 次: " + action + " [v4実行証拠](artifacts/training_v4_run_20261030.json)",
        path.read_text(),
        count=1,
        flags=re.M,
    )
    text = text.replace(
        "学習v1・v2は初期化中に失敗し、修正版v3を1回起動済み。現在の段階は[v3実行証拠](artifacts/training_v3_run_20261030.json)を参照する。",
        "学習v1〜v3は初期化中に失敗。依存関係を修正したv4の現在の段階は[v4実行証拠](artifacts/training_v4_run_20261030.json)を参照する。",
    )
    path.write_text(text)
    print(message)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["prepare", "launch", "observe", "record"])
    globals()[parser.parse_args().action]()
