"""Launch one authorized first training run; observe without retry or large downloads."""

import argparse
import ast
import base64
import fcntl
import hashlib
import io
import json
import os
import re
import signal
import subprocess
import sys
import zipfile
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import jupytext
import yaml

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp005_external_rebench_edit_sft"
ART = EXP / "artifacts"
sys.path.insert(0, str(EXP))
import run_execution as execution  # noqa: E402
from api_deadline import read_with_deadline  # noqa: E402
from inspect_output_inventory import inspect  # noqa: E402

STATE = ART / "training_run_20261030.json"
PREFLIGHT = ART / "training_preflight_20261030.json"
PREPARED = ART / "training_prepared_20261030.json"
PACKAGE = EXP / "kaggle/train"
SOURCE = EXP / f"{EXP.name}_train.py"


def now():
    return datetime.now(ZoneInfo("Asia/Tokyo")).isoformat()


def load(path):
    return json.loads(Path(path).read_text())


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def setup():
    assert not STATE.exists() and not PREPARED.exists(), "Prior launch/preparation exists"
    preflight = load(PREFLIGHT)
    assert preflight["new_kernel_checked"] and not preflight["control_retraining"]
    value = execution.config()
    value["runtime"]["gpu_session_limit_seconds"] = preflight["gpu_session_limit_seconds"]
    execution.write_config(value)
    jupytext.write(jupytext.read(SOURCE), SOURCE.with_suffix(".ipynb"))
    prepared = dict(
        at_jst=now(),
        config_sha256=sha(EXP / "config.yaml"),
        source_sha256=sha(SOURCE),
        notebook_sha256=sha(SOURCE.with_suffix(".ipynb")),
        preflight_sha256=sha(PREFLIGHT),
        authorization=preflight["authorization"],
        corpus_manifest_sha256=value["training"]["corpus_input"]["manifest_sha256"],
        wheel_manifest_sha256=value["training"]["wheel_manifest_sha256"],
    )
    execution.save(PREPARED, prepared)
    quota = next(q for q in preflight["quota"] if q["resource"] == "GPU")
    message = (
        f"{now()} 学習初回の承認とpush前確認: Gemma 4 31BのLoRA追加学習1条件、"
        "model/config各1、固定train/dev分割1回（交差検証なし）、booster 0、対照再学習なし。"
        f"private・L4×4・internet/TPU無効・コンペ接続あり。GPU quota残量{quota['remaining']}、"
        f"refreshAt={quota['refreshAt']}（API表記）、公式倍率2。"
        f"実行期限上限{preflight['gpu_session_limit_seconds']}秒、保存余裕10分。"
        "学習2047例・dev101例とmanifest SHAを固定。定期監視はPAUSEDのまま。"
        " [GPU枠と公式条件](artifacts/training_preflight_20261030.json)"
    )
    path = EXP / "SESSION_NOTES.md"
    path.write_text(
        path.read_text().replace(
            "## コマンドログ\n\n", "## コマンドログ\n\n- " + message + "\n\n", 1
        )
    )
    print(json.dumps(prepared))


def verify_package():
    prepared = load(PREPARED)
    for path, key in (
        (EXP / "config.yaml", "config_sha256"),
        (SOURCE, "source_sha256"),
        (SOURCE.with_suffix(".ipynb"), "notebook_sha256"),
        (PREFLIGHT, "preflight_sha256"),
    ):
        assert sha(path) == prepared[key], str(path)
    metadata = load(PACKAGE / "kernel-metadata.json")
    assert metadata["id"] == load(PREFLIGHT)["kernel"]
    assert metadata["enable_gpu"] and metadata["machine_shape"] == "NvidiaL4"
    assert not metadata["enable_internet"] and not metadata["enable_tpu"] and metadata["is_private"]
    assert metadata["competition_sources"] == ["gemma-4-developer-agent"]
    notebook = load(PACKAGE / metadata["code_file"])
    assert notebook["cells"][1:] == load(SOURCE.with_suffix(".ipynb"))["cells"]
    constants = {
        n.targets[0].id: ast.literal_eval(n.value)
        for n in ast.parse("".join(notebook["cells"][0]["source"])).body
        if isinstance(n, ast.Assign)
        and isinstance(n.targets[0], ast.Name)
        and n.targets[0].id in {"_KAGGLE_SUPPORT_ZIP_B64", "_KAGGLE_SUPPORT_MANIFEST"}
    }
    with zipfile.ZipFile(io.BytesIO(base64.b64decode(constants["_KAGGLE_SUPPORT_ZIP_B64"]))) as z:
        assert set(z.namelist()) == {"config.yaml", "project.yml", SOURCE.name}
        for name, expected in constants["_KAGGLE_SUPPORT_MANIFEST"].items():
            raw = z.read(name)
            assert (
                len(raw) == expected["bytes"]
                and hashlib.sha256(raw).hexdigest() == expected["sha256"]
            )
        assert yaml.safe_load(z.read("config.yaml")) == execution.config()
        assert z.read(SOURCE.name) == SOURCE.read_bytes()
    for target in ("check-exp", "test-exp", "validate-exp"):
        text = (ART / f"training_launch_{target}_20261030.log").read_text()
        assert text.strip() and "FAILED" not in text and "Traceback" not in text
        if target == "test-exp":
            assert re.search(r"\b\d+ passed", text) and " failed" not in text
        elif target == "check-exp":
            assert "files already formatted" in text
        else:
            assert "experiment validation passed (strict)" in text
    proof = dict(
        at_jst=now(),
        package_sha256=sha(PACKAGE / metadata["code_file"]),
        metadata_sha256=sha(PACKAGE / "kernel-metadata.json"),
        all_embedded_files_verified=True,
    )
    execution.save(ART / "training_launch_package_20261030.json", proof)
    return metadata, proof


def launch():
    with execution.execution_lock(ART / "execution.lock"):
        assert not STATE.exists(), "First push already attempted; never repeat"
        metadata, proof = verify_package()
        job = dict(
            at_jst=now(),
            kind="train",
            kernel=metadata["id"],
            version=1,
            phase="dispatching",
            launcher_pid=os.getpid(),
            authorization=load(PREFLIGHT)["authorization"],
            metadata=metadata,
            package=proof,
            prepared=load(PREPARED),
            additional_retry_authorized=False,
            automation_status="PAUSED",
        )
        execution.save(STATE, job)
        try:
            pushed = execution.make("push-kaggle-notebook", "NOTEBOOK=train")
            match = re.search(r"Kernel version (\d+) successfully pushed", pushed.stdout)
            assert match and int(match[1]) == 1, (
                "Unknown dispatch result; inspect without repeating"
            )
            job.update(phase="running", pushed_at_jst=now())
            execution.save(STATE, job)
            read_with_deadline(lambda: execution.verify_remote_metadata("train", metadata, 1), 90)
            job["remote_metadata_verified"] = True
            execution.save(STATE, job)
        except Exception as error:
            job.update(
                phase="dispatch_requires_inspection",
                error_type=type(error).__name__,
                error_detail=str(error)[-1500:],
            )
            execution.save(STATE, job)
            raise
    observe()


def observe(state_path=None):
    state_path = state_path or STATE
    job = load(state_path)
    remote = read_with_deadline(lambda: inspect(job), 90)
    assert remote.get("matches_latest_version"), "Never mix versions"
    log = ART / f"training_v{job['version']}_20261030.log"
    errors = log.with_suffix(".stderr")
    with log.open("w") as stdout, errors.open("w") as stderr:
        process = subprocess.Popen(
            ["uv", "run", "kaggle", "kernels", "logs", "-f", job["kernel"]],
            cwd=ROOT,
            env=execution.ENV,
            stdout=stdout,
            stderr=stderr,
            start_new_session=True,
        )
        try:
            process.wait(timeout=45)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGTERM)
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()
    text = log.read_text()
    remote = read_with_deadline(lambda: inspect(job), 90)
    assert remote.get("matches_latest_version"), "Version changed while reading logs"
    events = []
    for line in text.splitlines():
        if not line.startswith("{"):
            continue
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError:
            pass
    stages = [e for e in events if isinstance(e, dict) and "stage" in e]
    gpus = next((e["gpus"] for e in reversed(events) if isinstance(e, dict) and "gpus" in e), None)
    status = remote.get("version_status", {}).get("status")
    phase = {
        "COMPLETE": "complete_requires_output_verification",
        "ERROR": "failed_retry_not_authorized",
        "CANCEL_ACKNOWLEDGED": "cancelled_retry_not_authorized",
    }.get(status, "running")
    job.update(
        phase=phase,
        observed_at_jst=now(),
        observation=remote,
        log=dict(path=str(log), sha256=sha(log), bytes=log.stat().st_size),
        latest_stage=stages[-1] if stages else None,
        measured_gpus=gpus,
        optimizer_progress_confirmed=any(
            "'loss':" in line or '"loss":' in line for line in text.splitlines()
        ),
        log_tail=text[-3000:],
    )
    execution.save(state_path, job)
    print(
        json.dumps(
            {
                k: job[k]
                for k in ("phase", "observed_at_jst", "latest_stage", "measured_gpus", "log_tail")
            }
        )
    )


def record():
    job = load(STATE)
    proc = Path(f"/proc/{job['launcher_pid']}")
    cmd = (proc / "cmdline").read_bytes() if proc.exists() else b""
    controller = b"run_training_20261030.py launch" in cmd.replace(b"\0", b" ")
    with (ART / "execution.lock").open("a+") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            lock_state = "held"
        else:
            lock_state = "free"
            fcntl.flock(lock, fcntl.LOCK_UN)
    job["local_process"] = dict(
        launcher_pid=job["launcher_pid"],
        pid_exists=proc.exists(),
        controller_running=controller,
        execution_lock=lock_state,
    )
    execution.save(STATE, job)
    evidence = {
        "execution.training_run_20261030": job,
        "execution.jobs.train.1": dict(
            kind="train",
            version=1,
            metadata=job["metadata"],
            outcome=job["phase"],
            at=job.get("pushed_at_jst"),
        ),
        "execution.runner": dict(
            process_id=job["launcher_pid"],
            state="running" if controller else "controller_finished",
            entrypoint=str(Path(__file__).resolve()),
            lock=str(ART / "execution.lock"),
            heartbeat=str(STATE),
        ),
    }
    if job.get("measured_gpus"):
        evidence["kaggle.gpus"] = [
            dict(name=g["name"], memory_total_mib=g["memory_mib"]) for g in job["measured_gpus"]
        ]
        evidence["kaggle.resource"] = "NvidiaL4"
    execution.record(evidence, status="running")
    status = job.get("observation", {}).get("version_status", {}).get("status", "unknown")
    stage = job.get("latest_stage")
    message = (
        f"{now()} 初回学習Notebook v1を1回push。version指定状態{status}、"
        f"最新段階={stage.get('stage') if stage else '起動ログ未確認'}。"
        f"GPU実測={'確認済み' if job.get('measured_gpus') else '未確認'}、"
        f"lossのログ={'確認済み' if job.get('optimizer_progress_confirmed') else '未確認'}。"
        "学習2047例・dev101例、1条件・1 epoch、対照再学習なし。追加pushなし、定期監視PAUSED。"
        " [学習実行証拠](artifacts/training_run_20261030.json)"
    )
    next_action = (
        "学習v1の実機GPU情報、依存・モデル・入力照合、学習stepとloss、checkpoint保存を確認する。"
        "終了後は公開出力のmanifestと学習終了条件を検証する。追加pushはしない。"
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
        "- 次: " + next_action + " [学習実行証拠](artifacts/training_run_20261030.json)",
        path.read_text(),
        count=1,
        flags=re.M,
    )
    text = text.replace(
        "学習Notebookのパッケージは準備済み、GPU実行は未開始。",
        "学習v1を起動済み。現在の段階は[学習実行証拠](artifacts/training_run_20261030.json)を参照する。",
    )
    path.write_text(text)
    print(message)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "action", choices=["setup", "verify-package", "launch", "observe", "record"]
    )
    action = parser.parse_args().action
    if action == "setup":
        setup()
    elif action == "verify-package":
        verify_package()
    elif action == "launch":
        launch()
    elif action == "observe":
        observe()
    else:
        record()
