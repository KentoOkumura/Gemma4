"""One explicitly authorized training v2; never repeats a dispatch attempt."""

import argparse
import ast
import base64
import io
import json
import os
import re
import zipfile

import run_training_20261030 as first
from kaggle.api.kaggle_api_extended import KaggleApi

ART, EXP = first.ART, first.EXP
execution = first.execution
load, sha, now = first.load, first.sha, first.now
STATE = ART / "training_v2_run_20261030.json"
PLAN = ART / "training_v2_preflight_20261030.json"
REPAIR = ART / "training_process_repair_20261030.json"
AUTHORIZATION = "2026-10-30 user: 再実行してください（修正版学習v2を同条件で1回）"


def previous_terminal():
    previous = load(ART / "training_v1_failure_20261030.json")
    observation = first.read_with_deadline(lambda: first.inspect(previous), 90)
    assert observation["matches_latest_version"] and observation["latest_version"] == 1
    assert observation["version_status"]["status"] == "ERROR", observation
    return previous, observation


def prepare():
    assert not PLAN.exists() and not STATE.exists(), "Preparation/dispatch already exists"
    previous, observation = previous_terminal()
    repair = load(REPAIR)
    assert sha(first.SOURCE) == repair["repair_source_sha256"]
    assert sha(first.SOURCE.with_suffix(".ipynb")) == repair["repair_notebook_sha256"]
    assert sha(EXP / "config.yaml") == previous["prepared"]["config_sha256"]
    api = KaggleApi()
    api.authenticate()
    pages = first.read_with_deadline(
        lambda: api.competition_list_pages("gemma-4-developer-agent"), 90
    )
    guidance = next(p.content for p in pages if "accelerator" in p.name.lower())
    assert "twice" in guidance.lower() and "l4x4" in guidance.lower()
    raw = (ART / "training_v2_gpu_quota_20261030.json").read_text()
    quota = json.loads(raw[raw.index("[") :])
    config = execution.config()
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
    wheels = "kentookumura/exp005-training-wheels"
    rows = first.read_with_deadline(
        lambda: api.dataset_list(mine=True, search="exp005-training-wheels"), 90
    )
    row = next(r for r in rows if r and r.ref == wheels)
    wheel_status = first.read_with_deadline(lambda: api.dataset_status(wheels), 90)
    assert row.is_private and row.current_version_number == 1 and wheel_status == "ready"
    before = json.loads(json.dumps(config))
    config["runtime"]["gpu_session_limit_seconds"] = execution.quota_seconds(
        quota,
        2,
        config["runtime"]["notebook_time_limit_hours"] * 3600,
        config["training"]["deadline_margin_minutes"] * 60,
    )
    execution.save(ART / "training_v2_config_before_20261030.json", before)
    execution.write_config(config)
    evidence = dict(
        at_jst=now(),
        authorization=AUTHORIZATION,
        previous_version=observation,
        kernel=previous["kernel"],
        version=2,
        quota=quota,
        multiplier=2,
        official_guidance=guidance,
        official_guidance_url="https://www.kaggle.com/competitions/gemma-4-developer-agent/overview/upgraded-accelerators",
        gpu_session_limit_seconds=config["runtime"]["gpu_session_limit_seconds"],
        config_sha256=sha(EXP / "config.yaml"),
        source_sha256=sha(first.SOURCE),
        notebook_sha256=sha(first.SOURCE.with_suffix(".ipynb")),
        source_input=source,
        wheels_status=wheel_status,
        wheels_version=1,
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
    execution.save(PLAN, evidence)
    gpu = next(q for q in quota if q["resource"] == "GPU")
    path = EXP / "SESSION_NOTES.md"
    message = (
        f"{now()} 修正版学習v2を1回実行するユーザー承認。追加学習1条件・model/config各1・"
        "固定train/dev分割1回（CVなし）・booster 0・対照再学習なし。"
        "L4×4、private、internet/TPU無効、"
        f"GPU残量{gpu['remaining']}、refreshAt={gpu['refreshAt']}（API表記）、公式倍率2。"
        f"現在の枠へ期限上限だけ{evidence['gpu_session_limit_seconds']}秒に更新。"
        "固定教師・モデル・学習条件は維持。 "
        "[v2送信前確認](artifacts/training_v2_preflight_20261030.json)"
    )
    path.write_text(
        path.read_text().replace(
            "## コマンドログ\n\n", "## コマンドログ\n\n- " + message + "\n\n", 1
        )
    )
    print(
        json.dumps(
            {
                k: evidence[k]
                for k in ("at_jst", "quota", "gpu_session_limit_seconds", "config_sha256")
            },
            ensure_ascii=False,
        )
    )


def verify_package():
    plan, repair = load(PLAN), load(REPAIR)
    config = execution.config()
    before = load(ART / "training_v2_config_before_20261030.json")
    before["runtime"]["gpu_session_limit_seconds"] = plan["gpu_session_limit_seconds"]
    assert config == before
    assert sha(EXP / "config.yaml") == plan["config_sha256"]
    assert sha(first.SOURCE) == plan["source_sha256"] == repair["repair_source_sha256"]
    assert sha(first.SOURCE.with_suffix(".ipynb")) == repair["repair_notebook_sha256"]
    for check in repair["checks"].values():
        assert sha(EXP / check["path"]) == check["sha256"]
    metadata = load(first.PACKAGE / "kernel-metadata.json")
    assert metadata == load(ART / "training_v1_failure_20261030.json")["metadata"]
    notebook = load(first.PACKAGE / metadata["code_file"])
    assert notebook["cells"][1:] == load(first.SOURCE.with_suffix(".ipynb"))["cells"]
    constants = {
        n.targets[0].id: ast.literal_eval(n.value)
        for n in ast.parse("".join(notebook["cells"][0]["source"])).body
        if isinstance(n, ast.Assign)
        and isinstance(n.targets[0], ast.Name)
        and n.targets[0].id in {"_KAGGLE_SUPPORT_ZIP_B64", "_KAGGLE_SUPPORT_MANIFEST"}
    }
    with zipfile.ZipFile(io.BytesIO(base64.b64decode(constants["_KAGGLE_SUPPORT_ZIP_B64"]))) as z:
        assert set(z.namelist()) == {"config.yaml", "project.yml", first.SOURCE.name}
        for name, expected in constants["_KAGGLE_SUPPORT_MANIFEST"].items():
            raw = z.read(name)
            assert len(raw) == expected["bytes"]
            assert first.hashlib.sha256(raw).hexdigest() == expected["sha256"]
            assert raw == (first.ROOT / name if name == "project.yml" else EXP / name).read_bytes()
    return metadata, dict(
        at_jst=now(),
        package_sha256=sha(first.PACKAGE / metadata["code_file"]),
        all_embedded_files_verified=True,
    )


def launch():
    with execution.execution_lock(ART / "execution.lock"):
        assert not STATE.exists(), "v2 dispatch already attempted; never repeat"
        previous, prior_status = previous_terminal()
        metadata, proof = verify_package()
        first.read_with_deadline(
            lambda: execution.verify_remote_metadata("train", previous["metadata"], 1), 90
        )
        job = dict(
            at_jst=now(),
            kind="train",
            kernel=metadata["id"],
            version=2,
            phase="dispatching",
            launcher_pid=os.getpid(),
            authorization=AUTHORIZATION,
            metadata=metadata,
            package=proof,
            previous_version=prior_status,
            preflight=str(PLAN),
            further_retry_authorized=False,
            automation_status="PAUSED",
        )
        execution.save(STATE, job)
        try:
            pushed = execution.make("push-kaggle-notebook", "NOTEBOOK=train")
            match = re.search(r"Kernel version (\d+) successfully pushed", pushed.stdout)
            assert match and int(match[1]) == 2, "Unknown dispatch; inspect without repeating"
            job.update(phase="running", pushed_at_jst=now())
            execution.save(STATE, job)
            first.read_with_deadline(
                lambda: execution.verify_remote_metadata("train", metadata, 2), 90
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
    first.observe(STATE)
    job = load(STATE)
    events = []
    for line in first.Path(job["log"]["path"]).read_text().splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(event, dict) and "stage" in event:
            events.append(event)
    job["startup_events"] = events
    installer = next((e for e in events if e["stage"] == "training_fresh_process_start"), None)
    worker = next((e for e in events if e["stage"] == "training_packages_verified"), None)
    job["fresh_process_verified"] = bool(
        installer and worker and installer["installer_pid"] != worker["pid"]
    )
    job["tokenizer_verified"] = any(e["stage"] == "training_tokenizer_verified" for e in events)
    execution.save(STATE, job)


def record():
    job = load(STATE)
    log_text = first.Path(job["log"]["path"]).read_text()
    circular_import = (
        "ImportError: cannot import name 'dispatch_model' from partially initialized module "
        "'accelerate.big_modeling'"
    )
    if job["phase"] == "failed_retry_not_authorized" and circular_import in log_text:
        job["failure_analysis"] = {
            "version": 2,
            "observed_at_jst": job["observed_at_jst"],
            "stage": "verify_tokenizers_import",
            "exception": circular_import,
            "accelerate_version": "1.15.0",
            "fresh_process_verified": job["fresh_process_verified"],
            "optimizer_progress_confirmed": job["optimizer_progress_confirmed"],
            "log_sha256": sha(first.Path(job["log"]["path"])),
            "import_cycle": [
                "accelerate.big_modeling",
                "accelerate.hooks",
                "accelerate.utils",
                "accelerate.utils.bnb",
                "accelerate.big_modeling",
            ],
            "related_upstream_report": "https://github.com/huggingface/accelerate/issues/4173",
            "upstream_report_limit": (
                "Similar circular import reported; maintainer closed as not a real issue. "
                "Concurrent imports in this run have not been established."
            ),
            "dependency_repair_verified": False,
            "further_retry_authorized": False,
        }
    proc = first.Path(f"/proc/{job['launcher_pid']}")
    command = (proc / "cmdline").read_bytes() if proc.exists() else b""
    controller = b"retry_training_v2_20261030.py launch" in command.replace(b"\0", b" ")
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
    terminal_failure = job["phase"] in {
        "failed_retry_not_authorized",
        "cancelled_retry_not_authorized",
    }
    execution.record(
        {
            "execution.training_v2_run_20261030": job,
            "execution.jobs.train.2": dict(
                kind="train",
                version=2,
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
        },
        status="failed" if terminal_failure else "running",
    )
    message = (
        f"{now()} 観測記録更新。修正版学習v2は{job['pushed_at_jst']}に1回push済み。"
        "現在のversion指定状態は"
        f"{job['observation'].get('version_status', {}).get('status', 'unknown')}。"
        f"新しいprocess照合={job.get('fresh_process_verified', False)}、"
        f"tokenizer照合={job.get('tokenizer_verified', False)}、"
        f"学習lossログ={job['optimizer_progress_confirmed']}。"
        " [v2実行証拠](artifacts/training_v2_run_20261030.json)"
    )
    if job.get("failure_analysis"):
        message += (
            " Accelerateの循環importでtokenizer読み込み前に停止。"
            "新processへの移行は確認済み。今回の依存修復は未検証。"
        )
    next_action = (
        "学習v2は初期化中に失敗。Accelerateの循環importを修復・検証してから、"
        "追加retryの承認を確認する。教師データと学習条件は保持する。"
        if terminal_failure
        else (
            "学習v2の新しいprocess・tokenizer・入力照合、step/loss、保存出力を確認する。"
            "終了後に学習完了条件とmanifestを検証する。追加pushはしない。"
        )
    )
    for name, current, heading, history in (
        ("SESSION_NOTES.md", "現在の作業", "次のアクション", "コマンドログ"),
        ("result.md", None, "次", "実行証拠"),
    ):
        path = EXP / name
        text = path.read_text()
        if current:
            text = re.sub(
                rf"(## {current}\n).*?(?=\n## )",
                lambda m: m[1] + "\n- " + message + "\n",
                text,
                count=1,
                flags=re.S,
            )
        text = re.sub(
            rf"(## {heading}\n).*?(?=\n## |\Z)",
            lambda m: m[1] + "\n" + next_action + "\n",
            text,
            count=1,
            flags=re.S,
        )
        marker = f"## {history}\n\n"
        path.write_text(text.replace(marker, marker + "- " + message + "\n\n", 1))
    path = EXP / "README.md"
    text = re.sub(
        r"^- 次:.*$",
        "- 次: " + next_action + " [v2実行証拠](artifacts/training_v2_run_20261030.json)",
        path.read_text(),
        count=1,
        flags=re.M,
    )
    text = text.replace(
        "学習v1は初期化中に失敗。修正版の検査とpackage準備を終え、再実行承認待ち。現在の証拠は[修復記録](artifacts/training_process_repair_20261030.json)を参照する。",
        "学習v1は初期化中に失敗し、修正版v2を1回起動済み。現在の段階は[v2実行証拠](artifacts/training_v2_run_20261030.json)を参照する。",
    )
    path.write_text(text)
    print(message)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["prepare", "launch", "observe", "record"])
    globals()[parser.parse_args().action]()
