"""Evidence-gated training retries under the user's until-success authorization."""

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
AUTHORIZATION = "2026-10-30 user goal: 実行が成功するまで修正を繰り返してください"


def paths(version):
    assert version >= 6
    return ART / f"training_v{version}_run_20261030.json", ART / f"training_v{version}_preflight_20261030.json"


def prior_terminal(version):
    job = load(paths(version - 1)[0] if version > 6 else ART / "training_v5_run_20261030.json")
    observed = first.read_with_deadline(lambda: first.inspect(job), 90)
    assert observed["matches_latest_version"] and observed["latest_version"] == version - 1
    assert observed["version_status"]["status"] in {"ERROR", "CANCEL_ACKNOWLEDGED"}, observed
    return job, observed


def prepare(version, prepared):
    state, plan_path = paths(version)
    assert not state.exists() and not plan_path.exists(), "Existing plan/dispatch: inspect instead"
    job, observation = prior_terminal(version)
    proof = load(prepared)
    for path, key in ((EXP / "config.yaml", "config_sha256"), (first.SOURCE, "source_sha256"), (first.SOURCE.with_suffix(".ipynb"), "notebook_sha256")):
        assert sha(path) == proof[key], f"Repair changed after validation: {path}"
    for check in proof["checks"].values():
        assert sha(check["path"]) == check["sha256"]
    config = execution.config()
    api = KaggleApi()
    api.authenticate()
    pages = first.read_with_deadline(lambda: api.competition_list_pages("gemma-4-developer-agent"), 90)
    guidance = next(p.content for p in pages if "accelerator" in p.name.lower())
    assert "twice" in guidance.lower() and "l4x4" in guidance.lower()
    raw = first.subprocess.run(["uv", "run", "kaggle", "quota", "--format", "json"], cwd=first.ROOT, env=execution.ENV, check=True, capture_output=True, text=True, timeout=90).stdout
    quota = json.loads(raw[raw.index("["):])
    execution.save(ART / f"training_v{version}_gpu_quota_20261030.json", quota)
    source = first.read_with_deadline(lambda: first.inspect(dict(kind="corpus_training_input", kernel=config["training"]["corpus_input"]["kernel"], version=1)), 90)
    assert source["matches_latest_version"] and source["version_status"]["status"] == "COMPLETE"
    datasets = {}
    for identifier in ("kentookumura/exp005-training-wheels", "kentookumura/exp005-training-vision-wheels"):
        rows = first.read_with_deadline(lambda: api.dataset_list(mine=True, search=identifier.split("/")[1]), 60)
        row = next(r for r in rows if r and r.ref == identifier)
        status = first.read_with_deadline(lambda: api.dataset_status(identifier), 60)
        assert row.is_private and row.current_version_number == 1 and status == "ready"
        datasets[identifier] = dict(version=1, private=True, status=status)
    config["runtime"]["gpu_session_limit_seconds"] = execution.quota_seconds(quota, 2, config["runtime"]["notebook_time_limit_hours"] * 3600, config["training"]["deadline_margin_minutes"] * 60)
    execution.write_config(config)
    execution.make("prepare-kaggle-notebooks", "EXTRA_ARGS=--notebook train --no-src --run-on-push")
    metadata, package = inspect_package(config)
    # Runtime, competition, models and existing inputs remain fixed for this input repair.
    assert metadata == job["metadata"]
    plan = dict(at_jst=now(), authorization=AUTHORIZATION, version=version,
                previous_version=observation, prepared_repair=proof, prepared_repair_path=str(prepared),
                config_sha256=sha(EXP / "config.yaml"), source_sha256=sha(first.SOURCE),
                notebook_sha256=sha(first.SOURCE.with_suffix(".ipynb")), metadata=metadata, package=package,
                corpus=source, datasets=datasets, quota=quota, quota_multiplier=2,
                official_guidance=guidance,
                official_guidance_url="https://www.kaggle.com/competitions/gemma-4-developer-agent/overview/upgraded-accelerators",
                gpu_session_limit_seconds=config["runtime"]["gpu_session_limit_seconds"],
                dependency_supplement=config["training"]["dependency_supplement"],
                active_variants=1, model_configs=1, training_runs=1, folds=1, cross_validation=False,
                booster_count=0, control_retraining=False, training_examples=2047, dev_examples=101,
                further_retry_authorized=True, retry_requires_terminal_evidence_and_validated_repair=True)
    execution.save(plan_path, plan)
    gpu = next(q for q in quota if q["resource"] == "GPU")
    message = (f"{now()} 成功までの修復・再実行承認に基づく学習v{version}の準備。L4×4、GPU残量{gpu['remaining']}、"
               f"refreshAt={gpu['refreshAt']}（API表記）、公式倍率2、期限上限{plan['gpu_session_limit_seconds']}秒。"
               "新規1条件・model/config各1・固定train/dev分割（CVなし）・booster 0・対照再学習なし。教師・モデル・学習条件は維持。"
               f" [送信前確認](artifacts/{plan_path.name})")
    path = EXP / "SESSION_NOTES.md"
    path.write_text(path.read_text().replace("## コマンドログ\n\n", "## コマンドログ\n\n- " + message + "\n\n", 1))
    print(message)


def inspect_package(config):
    metadata = load(first.PACKAGE / "kernel-metadata.json")
    assert metadata["machine_shape"] == "NvidiaL4" and metadata["enable_gpu"]
    assert metadata["is_private"] and not metadata["enable_internet"] and not metadata["enable_tpu"]
    assert "gemma-4-developer-agent" in metadata["competition_sources"]
    assert set(metadata["model_sources"]) == set(config["runtime"]["kaggle"]["train"]["model_sources"])
    notebook = load(first.PACKAGE / metadata["code_file"])
    assert notebook["cells"][1:] == load(first.SOURCE.with_suffix(".ipynb"))["cells"]
    constants = {n.targets[0].id: ast.literal_eval(n.value) for n in ast.parse("".join(notebook["cells"][0]["source"])).body
                 if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)
                 and n.targets[0].id in {"_KAGGLE_SUPPORT_ZIP_B64", "_KAGGLE_SUPPORT_MANIFEST"}}
    expected = {"project.yml", *config["runtime"]["kaggle"]["train"]["bootstrap_files"]}
    with zipfile.ZipFile(io.BytesIO(base64.b64decode(constants["_KAGGLE_SUPPORT_ZIP_B64"]))) as archive:
        assert set(archive.namelist()) == expected == set(constants["_KAGGLE_SUPPORT_MANIFEST"])
        for name, entry in constants["_KAGGLE_SUPPORT_MANIFEST"].items():
            raw = archive.read(name)
            assert len(raw) == entry["bytes"] and first.hashlib.sha256(raw).hexdigest() == entry["sha256"]
            assert raw == (first.ROOT / name if name == "project.yml" else EXP / name).read_bytes()
    return metadata, dict(package_sha256=sha(first.PACKAGE / metadata["code_file"]), all_embedded_files_verified=True, embedded_files=sorted(expected))


def launch(version):
    state, plan_path = paths(version)
    with execution.execution_lock(ART / "execution.lock"):
        assert not state.exists(), "Dispatch already attempted; never repeat"
        prior, observation = prior_terminal(version)
        plan = load(plan_path)
        for path, key in ((EXP / "config.yaml", "config_sha256"), (first.SOURCE, "source_sha256"), (first.SOURCE.with_suffix(".ipynb"), "notebook_sha256")):
            assert sha(path) == plan[key]
        metadata, proof = inspect_package(execution.config())
        assert metadata == plan["metadata"] and proof == plan["package"]
        first.read_with_deadline(lambda: execution.verify_remote_metadata("train", prior["metadata"], version - 1), 90)
        job = dict(at_jst=now(), kind="train", kernel=metadata["id"], version=version, phase="dispatching",
                   launcher_pid=os.getpid(), authorization=AUTHORIZATION, metadata=metadata, package=proof,
                   previous_version=observation, preflight=str(plan_path), further_retry_authorized=True,
                   retry_requires_terminal_evidence_and_validated_repair=True, automation_status="PAUSED")
        execution.save(state, job)
        try:
            pushed = execution.make("push-kaggle-notebook", "NOTEBOOK=train")
            match = re.search(r"Kernel version (\d+) successfully pushed", pushed.stdout)
            assert match and int(match[1]) == version, "Unknown dispatch: inspect without repeating"
            job.update(phase="running", pushed_at_jst=now())
            execution.save(state, job)
            first.read_with_deadline(lambda: execution.verify_remote_metadata("train", metadata, version), 90)
            job["remote_metadata_verified"] = True
            execution.save(state, job)
        except Exception as error:
            job.update(phase="dispatch_requires_inspection", error_type=type(error).__name__, error_detail=str(error)[-1000:])
            execution.save(state, job)
            raise
    observe(version)


def observe(version):
    state, plan_path = paths(version)
    observer.STATE = state
    observer.observe()
    job = load(state)
    job["phase"] = {"failed_retry_not_authorized": "failed_requires_repair", "cancelled_retry_not_authorized": "cancelled_requires_inspection"}.get(job["phase"], job["phase"])
    if not job.get("observation", {}).get("version_status", {}).get("status"):
        job["phase"] = "status_unconfirmed"
    events = {e["stage"]: e for e in job["startup_events"]}
    expected = load(plan_path)["dependency_supplement"]
    job["dependency_supplement_verified"] = events.get("training_dependency_supplement_verified", {}).get("supplement") == dict(wheels=expected["wheels"], versions=expected["required_versions"])
    job["vision_runtime_verified"] = "training_vision_runtime_verified" in events
    job["gemma_import_verified"] = "training_gemma_import_verified" in events
    text = first.Path(job["log"]["path"]).read_text()
    job["supplement_install_paths"] = sorted(set(re.findall(r"^Processing (/kaggle/input/[^\n]*(?:torchvision|torchaudio)-[^\n]+\.whl)$", text, re.M)))
    job["base_environment_versions"] = {name: value for name, value in re.findall(r"Found existing installation: (torchvision|torchaudio) ([^\s]+)", text)}
    execution.save(state, job)
    print(json.dumps({k: job[k] for k in ("version", "phase", "observed_at_jst", "latest_stage", "dependency_supplement_verified", "vision_runtime_verified", "gemma_import_verified", "tokenizer_verified", "optimizer_progress_confirmed")}))


def record(version):
    state, plan_path = paths(version)
    job = load(state)
    if not job.get("observation", {}).get("version_status", {}).get("status"):
        job["phase"] = "status_unconfirmed"
    failed = job["phase"] in {"failed_requires_repair", "cancelled_requires_inspection"}
    proc = first.Path(f"/proc/{job['launcher_pid']}")
    command = (proc / "cmdline").read_bytes() if proc.exists() else b""
    controller = b"training_retry_control_20261030.py launch" in command.replace(b"\0", b" ")
    with (ART / "execution.lock").open("a+") as lock:
        try:
            first.fcntl.flock(lock, first.fcntl.LOCK_EX | first.fcntl.LOCK_NB)
        except BlockingIOError:
            lock_state = "held"
        else:
            lock_state = "free"
            first.fcntl.flock(lock, first.fcntl.LOCK_UN)
    job["local_process"] = dict(launcher_pid=job["launcher_pid"], pid_exists=proc.exists(), controller_running=controller, execution_lock=lock_state)
    execution.save(state, job)
    execution.record({f"execution.training_v{version}_run_20261030": job,
                      f"execution.jobs.train.{version}": dict(kind="train", version=version, metadata=job["metadata"], outcome=job["phase"], at=job["pushed_at_jst"]),
                      "execution.runner": dict(process_id=job["launcher_pid"], state="running" if controller else "controller_finished", entrypoint=str(first.Path(__file__).resolve()), heartbeat=str(state)),
                      "execution.training_until_success_authorization": AUTHORIZATION,
                      **({"kaggle.gpus": [dict(name=g["name"], memory_total_mib=g["memory_mib"]) for g in job["measured_gpus"]], "kaggle.resource": "NvidiaL4"} if job.get("measured_gpus") else {})}, status="failed" if failed else "running")
    remote_status = job.get("observation", {}).get("version_status", {}).get("status", "unknown")
    message = (f"{now()} 学習v{version}を{job['pushed_at_jst']}に1回push。version指定状態={remote_status}、"
               f"依存版/SHA/import確認={job['dependency_supplement_verified']}、CPU/CUDA画像演算={job['vision_runtime_verified']}、"
               f"Gemma4 class import={job['gemma_import_verified']}、tokenizer照合={job['tokenizer_verified']}、lossログ={job['optimizer_progress_confirmed']}。"
               f" [実行証拠](artifacts/{state.name})")
    action = ("直近versionの失敗原因を修正・検査してから、成功までの承認に基づき次versionを1回開始する。" if failed else f"学習v{version}のstep/lossと、1 epoch完了・保存adapterの検証まで確認を続ける。") + " 定期automationはPAUSED。"
    for name, heading, history in (("SESSION_NOTES.md", "次のアクション", "コマンドログ"), ("result.md", "次", "実行証拠")):
        path = EXP / name
        text = path.read_text()
        if name == "SESSION_NOTES.md":
            text = re.sub(r"(## 現在の作業\n).*?(?=\n## )", lambda m: m[1] + "\n- " + message + "\n", text, count=1, flags=re.S)
        text = re.sub(rf"(## {heading}\n).*?(?=\n## |\Z)", lambda m: m[1] + "\n" + action + "\n", text, count=1, flags=re.S)
        path.write_text(text.replace(f"## {history}\n\n", f"## {history}\n\n- " + message + "\n\n", 1))
    path = EXP / "README.md"
    path.write_text(re.sub(r"^- 次:.*$", "- 次: " + action + f" [実行証拠](artifacts/{state.name})", path.read_text(), count=1, flags=re.M))
    print(message)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["prepare", "launch", "observe", "record"])
    parser.add_argument("--version", type=int, required=True)
    parser.add_argument("--prepared", type=first.Path)
    args = parser.parse_args()
    if args.action == "prepare":
        assert args.prepared
        prepare(args.version, args.prepared)
    else:
        globals()[args.action](args.version)
