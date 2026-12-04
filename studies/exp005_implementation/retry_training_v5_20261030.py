"""One explicitly authorized vision-dependency repair retry, with versioned evidence."""

import argparse
import ast
import base64
import io
import json
import os
import re
import zipfile

import retry_training_v3_20261030 as observer
import run_training_20261030 as first
from kaggle.api.kaggle_api_extended import KaggleApi

ART, EXP = first.ART, first.EXP
execution, load, sha, now = first.execution, first.load, first.sha, first.now
STATE = ART / "training_v5_run_20261030.json"
PLAN = ART / "training_v5_preflight_20261030.json"
REPAIR = ART / "vision_compatibility_review_20261030"
DATASET = "kentookumura/exp005-training-vision-wheels"
AUTHORIZATION = "2026-10-30 user: torchvision側の依存関係を修正して再実行してください（学習v5を1回）"


def prior_terminal():
    job = load(ART / "training_v4_run_20261030.json")
    observed = first.read_with_deadline(lambda: first.inspect(job), 90)
    assert observed["matches_latest_version"] and observed["latest_version"] == 4
    assert observed["version_status"]["status"] == "ERROR"
    return job, observed


def prepare():
    assert not PLAN.exists() and not STATE.exists(), "Preparation already exists"
    job, observation = prior_terminal()
    config = execution.config()
    before = first.yaml.safe_load((REPAIR / "before_config.yaml").read_text())
    expected = json.loads(json.dumps(before))
    expected["training"]["dependency_supplement"] = config["training"]["dependency_supplement"]
    expected["training"]["vision_runtime"] = {"cuda_version": "13.0"}
    expected["runtime"]["kaggle"]["train"]["dataset_sources"].append(DATASET)
    assert config == expected, "Unexpected learning configuration change"
    supplement = config["training"]["dependency_supplement"]
    for name, entry in before["training"]["dependency_supplement"]["wheels"].items():
        assert supplement["wheels"][name] == entry and sha(EXP / entry["file"]) == entry["sha256"]
    registration = load(REPAIR / "registration.json")
    assert registration["ready"] and registration["private"] and registration["version"] == 1
    for name in ("torchvision", "torchaudio"):
        entry = supplement["wheels"][name]
        assert registration["files"][entry["file"]]["sha256"] == entry["sha256"]
    api = KaggleApi()
    api.authenticate()
    pages = first.read_with_deadline(lambda: api.competition_list_pages("gemma-4-developer-agent"), 90)
    guidance = next(p.content for p in pages if "accelerator" in p.name.lower())
    assert "twice" in guidance.lower() and "l4x4" in guidance.lower()
    raw = (ART / "training_v5_gpu_quota_20261030.json").read_text()
    quota = json.loads(raw[raw.index("["):])
    source = first.read_with_deadline(lambda: first.inspect(dict(kind="corpus_training_input", kernel=config["training"]["corpus_input"]["kernel"], version=1)), 90)
    assert source["matches_latest_version"] and source["version_status"]["status"] == "COMPLETE"
    inputs = {}
    for identifier in ("kentookumura/exp005-training-wheels", DATASET):
        rows = first.read_with_deadline(lambda: api.dataset_list(mine=True, search=identifier.split("/")[1]), 60)
        row = next(r for r in rows if r and r.ref == identifier)
        status = first.read_with_deadline(lambda: api.dataset_status(identifier), 60)
        assert row.is_private and row.current_version_number == 1 and status == "ready"
        inputs[identifier] = dict(version=1, private=True, status=status)
    config["runtime"]["gpu_session_limit_seconds"] = execution.quota_seconds(quota, 2, config["runtime"]["notebook_time_limit_hours"] * 3600, config["training"]["deadline_margin_minutes"] * 60)
    execution.write_config(config)
    checks = {}
    for name in ("test-exp", "check-exp", "validate-exp"):
        path = ART / f"vision_repair_{name}_20261030.log"
        text = path.read_text()
        if name == "test-exp":
            assert re.search(r"\d+ passed", text) and " failed" not in text and "ERROR" not in text
        elif name == "check-exp":
            assert "All checks passed!" in text and "files already formatted" in text
        else:
            assert "experiment validation passed (strict)" in text
        checks[name] = dict(path=str(path), sha256=sha(path))
    proof = dict(at_jst=now(), authorization=AUTHORIZATION, previous_version=observation,
                 kernel=job["kernel"], version=5, quota=quota, multiplier=2,
                 official_guidance=guidance,
                 official_guidance_url="https://www.kaggle.com/competitions/gemma-4-developer-agent/overview/upgraded-accelerators",
                 gpu_session_limit_seconds=config["runtime"]["gpu_session_limit_seconds"],
                 config_sha256=sha(EXP / "config.yaml"), source_sha256=sha(first.SOURCE), notebook_sha256=sha(first.SOURCE.with_suffix(".ipynb")),
                 source_input=source, datasets=inputs, dependency_supplement=supplement,
                 registration=registration, checks=checks,
                 native_gpu_execution_tested_locally=False, active_variants=1, model_configs=1,
                 training_runs=1, folds=1, cross_validation=False, booster_count=0,
                 control_retraining=False, training_examples=2047, dev_examples=101, further_retry_authorized=False)
    execution.save(PLAN, proof)
    gpu = next(q for q in quota if q["resource"] == "GPU")
    message = (f"{now()} 学習v5を1回実行する承認。新規1条件・model/config各1・固定train/dev分割（CVなし）・booster 0・対照再学習なし。"
               f"L4×4、GPU残量{gpu['remaining']}、refreshAt={gpu['refreshAt']}（API表記）、公式倍率2、期限上限{proof['gpu_session_limit_seconds']}秒。"
               "教師・モデル・学習設定は維持。 [v5送信前確認](artifacts/training_v5_preflight_20261030.json)")
    path = EXP / "SESSION_NOTES.md"
    path.write_text(path.read_text().replace("## コマンドログ\n\n", "## コマンドログ\n\n- " + message + "\n\n", 1))
    print(message)


def verify_package():
    plan = load(PLAN)
    for path, key in ((EXP / "config.yaml", "config_sha256"), (first.SOURCE, "source_sha256"), (first.SOURCE.with_suffix(".ipynb"), "notebook_sha256")):
        assert sha(path) == plan[key]
    for check in plan["checks"].values():
        assert sha(check["path"]) == check["sha256"]
    metadata = load(first.PACKAGE / "kernel-metadata.json")
    expected_metadata = load(ART / "training_v4_run_20261030.json")["metadata"]
    expected_metadata["dataset_sources"].append(DATASET)
    assert metadata == expected_metadata
    notebook = load(first.PACKAGE / metadata["code_file"])
    assert notebook["cells"][1:] == load(first.SOURCE.with_suffix(".ipynb"))["cells"]
    constants = {n.targets[0].id: ast.literal_eval(n.value) for n in ast.parse("".join(notebook["cells"][0]["source"])).body
                 if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)
                 and n.targets[0].id in {"_KAGGLE_SUPPORT_ZIP_B64", "_KAGGLE_SUPPORT_MANIFEST"}}
    expected = {"config.yaml", "project.yml", first.SOURCE.name} | {e["file"] for e in plan["dependency_supplement"]["wheels"].values() if not e.get("input_dir")}
    with zipfile.ZipFile(io.BytesIO(base64.b64decode(constants["_KAGGLE_SUPPORT_ZIP_B64"]))) as archive:
        assert set(archive.namelist()) == expected == set(constants["_KAGGLE_SUPPORT_MANIFEST"])
        for name, entry in constants["_KAGGLE_SUPPORT_MANIFEST"].items():
            raw = archive.read(name)
            assert len(raw) == entry["bytes"] and first.hashlib.sha256(raw).hexdigest() == entry["sha256"]
            assert raw == (first.ROOT / name if name == "project.yml" else EXP / name).read_bytes()
    return metadata, dict(at_jst=now(), package_sha256=sha(first.PACKAGE / metadata["code_file"]), all_embedded_files_verified=True, embedded_files=sorted(expected))


def launch():
    with execution.execution_lock(ART / "execution.lock"):
        assert not STATE.exists(), "v5 already attempted; never repeat"
        prior, observation = prior_terminal()
        metadata, proof = verify_package()
        first.read_with_deadline(lambda: execution.verify_remote_metadata("train", prior["metadata"], 4), 90)
        job = dict(at_jst=now(), kind="train", kernel=metadata["id"], version=5, phase="dispatching",
                   launcher_pid=os.getpid(), authorization=AUTHORIZATION, metadata=metadata, package=proof,
                   previous_version=observation, preflight=str(PLAN), further_retry_authorized=False, automation_status="PAUSED")
        execution.save(STATE, job)
        try:
            pushed = execution.make("push-kaggle-notebook", "NOTEBOOK=train")
            match = re.search(r"Kernel version (\d+) successfully pushed", pushed.stdout)
            assert match and int(match[1]) == 5, "Unknown dispatch; inspect without repeating"
            job.update(phase="running", pushed_at_jst=now())
            execution.save(STATE, job)
            first.read_with_deadline(lambda: execution.verify_remote_metadata("train", metadata, 5), 90)
            job["remote_metadata_verified"] = True
            execution.save(STATE, job)
        except Exception as error:
            job.update(phase="dispatch_requires_inspection", error_type=type(error).__name__, error_detail=str(error)[-1200:])
            execution.save(STATE, job)
            raise
    observe()


def observe():
    observer.STATE = STATE
    observer.observe()
    job = load(STATE)
    events = {e["stage"]: e for e in job["startup_events"]}
    expected = load(PLAN)["dependency_supplement"]
    job["dependency_supplement_verified"] = events.get("training_dependency_supplement_verified", {}).get("supplement") == dict(wheels=expected["wheels"], versions=expected["required_versions"])
    job["vision_runtime_verified"] = "training_vision_runtime_verified" in events
    job["gemma_import_verified"] = "training_gemma_import_verified" in events
    execution.save(STATE, job)
    print(json.dumps({k: job[k] for k in ("version", "phase", "observed_at_jst", "latest_stage", "dependency_supplement_verified", "vision_runtime_verified", "gemma_import_verified", "tokenizer_verified", "optimizer_progress_confirmed")}))


def record():
    job = load(STATE)
    failed = job["phase"] in {"failed_retry_not_authorized", "cancelled_retry_not_authorized"}
    if failed and "FileNotFoundError" in job["log_tail"] and "torchvision-0.28.0" in job["log_tail"]:
        job["failure_analysis"] = dict(
            category="data_path", version=5,
            stage="supplement_verification_before_install",
            missing_file="/kaggle/input/datasets/kentookumura/exp005-training-vision-wheels/torchvision-0.28.0-cp312-cp312-manylinux_2_28_x86_64.whl",
            dataset_ready_and_all_files_sha_verified=True,
            remote_metadata_has_dataset=True,
            actual_mount_path_unverified=True,
            training_started=False,
            log_sha256=sha(job["log"]["path"]),
            prepared_repair=str(ART / "vision_mount_repair_20261030/prepared.json"),
            further_retry_authorized=False,
        )
    proc = first.Path(f"/proc/{job['launcher_pid']}")
    command = (proc / "cmdline").read_bytes() if proc.exists() else b""
    controller = b"retry_training_v5_20261030.py launch" in command.replace(b"\0", b" ")
    with (ART / "execution.lock").open("a+") as lock:
        try:
            first.fcntl.flock(lock, first.fcntl.LOCK_EX | first.fcntl.LOCK_NB)
        except BlockingIOError:
            lock_state = "held"
        else:
            lock_state = "free"
            first.fcntl.flock(lock, first.fcntl.LOCK_UN)
    job["local_process"] = dict(launcher_pid=job["launcher_pid"], pid_exists=proc.exists(), controller_running=controller, execution_lock=lock_state)
    execution.save(STATE, job)
    execution.record({"execution.training_v5_run_20261030": job,
                      "execution.jobs.train.5": dict(kind="train", version=5, metadata=job["metadata"], outcome=job["phase"], at=job["pushed_at_jst"]),
                      "execution.runner": dict(process_id=job["launcher_pid"], state="running" if controller else "controller_finished", entrypoint=str(first.Path(__file__).resolve()), heartbeat=str(STATE)),
                      "execution.vision_compatibility_repair_20261030": load(PLAN),
                      **({"kaggle.gpus": [dict(name=g["name"], memory_total_mib=g["memory_mib"]) for g in job["measured_gpus"]], "kaggle.resource": "NvidiaL4"} if job.get("measured_gpus") else {})}, status="failed" if failed else "running")
    message = (f"{now()} 学習v5を{job['pushed_at_jst']}に1回push。version指定状態={job['observation']['version_status']['status']}、"
               f"依存版/SHA/import確認={job['dependency_supplement_verified']}、CPU/CUDA画像演算={job['vision_runtime_verified']}、"
               f"Gemma4 class import={job['gemma_import_verified']}、tokenizer照合={job['tokenizer_verified']}、lossログ={job['optimizer_progress_confirmed']}。"
               " [v5実行証拠](artifacts/training_v5_run_20261030.json)")
    action = ("学習v5の失敗箇所をログと照合する。追加pushは未承認。" if failed else "学習v5の入力照合・step/loss・保存出力を確認する。") + " 定期監視はPAUSED。"
    if job.get("failure_analysis"):
        message += " 追加wheelの指定入力パスが存在せず、導入前に停止。torchvision修復の実機確認と学習stepは未到達。"
        action = "入力の2種類の配置を照合する修正・関連検査・送信準備済み。実際のmount先は未確認。学習v6を1回実行する追加承認待ち。定期監視はPAUSED。 [修正証拠](artifacts/vision_mount_repair_20261030/prepared.json)"
    for name, heading, history in (("SESSION_NOTES.md", "次のアクション", "コマンドログ"), ("result.md", "次", "実行証拠")):
        path = EXP / name
        text = path.read_text()
        if name == "SESSION_NOTES.md":
            text = re.sub(r"(## 現在の作業\n).*?(?=\n## )", lambda m: m[1] + "\n- " + message + "\n", text, count=1, flags=re.S)
        text = re.sub(rf"(## {heading}\n).*?(?=\n## |\Z)", lambda m: m[1] + "\n" + action + "\n", text, count=1, flags=re.S)
        path.write_text(text.replace(f"## {history}\n\n", f"## {history}\n\n- " + message + "\n\n", 1))
    path = EXP / "README.md"
    text = re.sub(r"^- 次:.*$", "- 次: " + action + " [v5実行証拠](artifacts/training_v5_run_20261030.json)", path.read_text(), count=1, flags=re.M)
    text = text.replace("依存関係を修正したv4の現在の段階は[v4実行証拠](artifacts/training_v4_run_20261030.json)を参照する。", "依存関係を修正したv4も初期化で停止。画像・音声依存を修正したv5は[v5実行証拠](artifacts/training_v5_run_20261030.json)を参照する。")
    path.write_text(text)
    print(message)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["prepare", "launch", "observe", "record"])
    globals()[parser.parse_args().action]()
