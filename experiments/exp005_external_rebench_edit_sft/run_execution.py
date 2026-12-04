"""Continue the authorized experiment once its background input jobs finish.

This is one execution, not a recurring scheduler. It never submits to the
competition or makes an adoption/completion decision for the user.
"""

from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import time
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

import yaml

EXPERIMENT = Path(__file__).resolve().parent
ROOT = EXPERIMENT.parents[1]
ARTIFACTS = EXPERIMENT / "artifacts"
CONFIG_PATH = EXPERIMENT / "config.yaml"
OWNER = "kentookumura"
ENV = dict(
    os.environ,
    PYTHONDONTWRITEBYTECODE="1",
    UV_CACHE_DIR="/tmp/uv-cache",
    RUFF_CACHE_DIR="/tmp/ruff-cache",
)


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    temporary.replace(path)


def config():
    return yaml.safe_load(CONFIG_PATH.read_text())


def write_config(value):
    temporary = CONFIG_PATH.with_suffix(".yaml.tmp")
    temporary.write_text(yaml.safe_dump(value, allow_unicode=True, sort_keys=False))
    temporary.replace(CONFIG_PATH)


def event(stage, **details):
    item = {
        "at": datetime.now(UTC).isoformat(),
        "stage": stage,
        "process_id": os.getpid(),
        **details,
    }
    save(ARTIFACTS / "execution_state.json", item)
    with (ARTIFACTS / "execution_events.jsonl").open("a") as stream:
        stream.write(json.dumps(item, ensure_ascii=False) + "\n")
    print(json.dumps(item, ensure_ascii=False), flush=True)
    if stage in {
        "notebook_started",
        "notebook_monitor_resumed",
        "notebook_output_downloaded",
        "execution_stopped",
        "comparison_finished_user_judgment_pending",
        "preparing_inputs",
    }:
        notes = EXPERIMENT / "SESSION_NOTES.md"
        description = {
            "notebook_started": "Kaggle Notebookを開始",
            "notebook_monitor_resumed": "既存Kaggle Notebookの監視を再開",
            "notebook_output_downloaded": "Kaggle出力を取得",
            "execution_stopped": "継続処理を停止",
            "comparison_finished_user_judgment_pending": "比較実行終了。採否はユーザー確認待ち",
            "preparing_inputs": "入力取得と依存パッケージ準備を再開",
        }[stage]
        references = {
            key: details[key]
            for key in ("kind", "kernel", "version", "output", "log", "error")
            if key in details
        }
        entry = (
            "\n- "
            + item["at"]
            + ": "
            + description
            + " "
            + json.dumps(references, ensure_ascii=False)
            + "\n"
        )
        text = notes.read_text()
        heading = "### 自動継続の実行記録\n" if "### 自動継続の実行記録" not in text else ""
        text = text.replace("## 次のアクション", heading + entry + "\n## 次のアクション", 1)
        if stage in {
            "notebook_started",
            "notebook_monitor_resumed",
            "execution_stopped",
            "comparison_finished_user_judgment_pending",
            "preparing_inputs",
        }:
            current = (
                "継続処理は停止した。原因と生成物は実行記録を参照する。"
                if stage == "execution_stopped"
                else "学習と比較の実行が終了した。採否と完了はユーザー確認待ち。"
            )
            if stage in {"notebook_started", "notebook_monitor_resumed"}:
                current = {
                    "dependencies": "Kaggle CPUで外部課題の依存環境を準備している。",
                    "data": "Kaggle CPUで教師データを生成している。",
                    "train": "Kaggle L4×4でLoRAを学習している。",
                    "inference": "Kaggle L4×4でadapter有無の比較を実行している。",
                }.get(details["kind"], "Kaggle CPUで確認済み生成物を保存している。")
                if details["kind"].startswith("deps_worker_"):
                    current = "Kaggle CPUの複数Notebookで外部課題の依存環境を並列に準備している。"
                elif (
                    details["kind"] == "dependencies"
                    and config()["external_data"].get("dependency_parallel_workers", 1) > 1
                ):
                    current = "Kaggle CPUの現行Notebookを継続し、出力保存後に課題の並列実行へ移る。"
            if stage == "preparing_inputs":
                current = "入力取得と外部課題の依存パッケージ準備を実行している。"
            text = re.sub(
                r"## 現在の作業\n.*?(?=\n## )",
                "## 現在の作業\n\n- " + current + "\n",
                text,
                count=1,
                flags=re.S,
            )
            readme = EXPERIMENT / "README.md"
            readme.write_text(
                re.sub(
                    r"^- 次:.*$",
                    "- 次: " + current + "[実行記録](SESSION_NOTES.md)を参照する。",
                    readme.read_text(),
                    count=1,
                    flags=re.M,
                )
            )
        notes.write_text(text)
        evidence = {
            "execution.stage": stage,
            "execution.latest_event": {
                key: value for key, value in item.items() if key != "readouts"
            },
        }
        if stage == "notebook_started":
            evidence[f"execution.jobs.{details['kind']}.{details['version']}"] = item
        record(evidence)


def record(evidence, status=None):
    options = [
        "EXTRA_ARGS="
        + shlex.join(
            [
                item
                for key, value in evidence.items()
                for item in ("--evidence", key + "=" + json.dumps(value, ensure_ascii=False))
            ]
        )
    ]
    if status:
        options.append("STATUS=" + status)
    make("record-exp", *options)


def command(argv, *, check=True):
    result = subprocess.run(argv, cwd=ROOT, env=ENV, capture_output=True, text=True)
    print(result.stdout, end="", flush=True)
    if result.stderr:
        print(result.stderr, end="", flush=True)
    if check and result.returncode:
        # CLI progress bars can be hundreds of KB. The full output is printed
        # above; passing it again to record-exp can exceed the OS argument limit
        # and prevent the original failure from being recorded.
        detail = result.stderr
        if len(detail) > 4000:
            detail = "[truncated; full output in execution.log]\n" + detail[-4000:]
        raise RuntimeError(f"Command failed ({result.returncode}): {argv}\n{detail}")
    return result


def kaggle(*args, check=True):
    return command(["uv", "run", "kaggle", *map(str, args)], check=check)


def make(target, *options):
    return command(["make", target, "EXP=" + EXPERIMENT.name, *options])


def verify_manifest(directory):
    directory = Path(directory)
    manifest = json.loads((directory / "input_manifest.json").read_text())
    for name, expected in manifest["files"].items():
        path = (directory / name).resolve()
        if not path.is_relative_to(directory.resolve()):
            raise ValueError("Manifest path escaped the input directory")
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
                raise ValueError("Input hash mismatch: " + name)
    return manifest


def source(dataset):
    return f"{OWNER}/{dataset}"


def mount(dataset):
    return f"/kaggle/input/datasets/{OWNER}/{dataset}"


def dataset(directory, slug):
    from dataset_registration import create_private_dataset
    from kaggle.api.kaggle_api_extended import KaggleApi

    directory = Path(directory)
    identifier = source(slug)
    save(
        directory / "dataset-metadata.json",
        {"id": identifier, "title": slug, "licenses": [{"name": "other"}]},
    )
    api = KaggleApi()
    api.authenticate()
    receipt_path = ARTIFACTS / "kaggle_metadata" / ("dataset-" + slug + ".json")
    manifest_sha = hashlib.sha256((directory / "input_manifest.json").read_bytes()).hexdigest()
    accepted = json.loads(receipt_path.read_text()) if receipt_path.is_file() else {}
    already_uploaded = accepted.get("manifest_sha256") == manifest_sha
    exists = False
    page = 1
    while not already_uploaded and (rows := api.dataset_list(mine=True, search=slug, page=page)):
        if any(row and row.ref == identifier for row in rows):
            exists = True
            break
        page += 1
    if not already_uploaded and not exists:
        create_private_dataset(api, directory)
    elif not already_uploaded:
        kaggle(
            "datasets",
            "version",
            "-p",
            directory,
            "--dir-mode",
            "tar",
            "--keep-tabular",
            "-m",
            "Authorized exp005 execution artifacts",
        )
    if not already_uploaded:
        save(
            receipt_path,
            {"dataset": identifier, "manifest_sha256": manifest_sha, "state": "accepted"},
        )
    pending_recorded = False
    while True:
        result = kaggle("datasets", "status", identifier, "--format", "json", check=False)
        if result.returncode:
            if not any(
                code + " Client Error" in result.stderr or code + " Server Error" in result.stderr
                for code in ("403", "404", "429", "500", "502", "503", "504")
            ):
                raise RuntimeError("Dataset status could not be checked: " + identifier)
            if not pending_recorded:
                event(
                    "dataset_processing_pending",
                    dataset=identifier,
                    upload_receipt=str(receipt_path),
                )
                pending_recorded = True
            time.sleep(30)
            continue
        state = json.loads(result.stdout)["status"]
        if state == "ready":
            break
        if state in {"error", "failed"}:
            raise RuntimeError("Dataset processing failed: " + identifier)
        time.sleep(30)
    save(receipt_path, {"dataset": identifier, "manifest_sha256": manifest_sha, "state": "ready"})
    event("dataset_ready", dataset=identifier)
    return identifier


def attach(value, kind, *identifiers):
    settings = value["runtime"]["kaggle"][kind]
    settings["dataset_sources"] = list(
        dict.fromkeys([*settings.get("dataset_sources", []), *identifiers])
    )


def attach_kernel(value, kind, identifier):
    settings = value["runtime"]["kaggle"][kind]
    settings["kernel_sources"] = list(
        dict.fromkeys([*settings.get("kernel_sources", []), identifier])
    )


def is_dependency_worker(kind):
    return kind == "dependencies" or kind.startswith("deps_worker_")


def dependency_checkpoint_kind(source_kind, version):
    if source_kind == "dependencies":
        return f"deps_saved_{version:03d}"
    return f"deps_saved_w{int(source_kind.rsplit('_', 1)[1])}_{version:03d}"


def prepare_dependency_checkpoint(output, version, *, source_kind="dependencies"):
    from kaggle_checkpoints import configure_checkpoint_notebook

    value = config()
    original_sha = hashlib.sha256((output / "input_manifest.json").read_bytes()).hexdigest()
    kernel = value["runtime"]["kaggle"][source_kind].get("kernel_id")
    if not kernel:
        kernel = json.loads((EXPERIMENT / "metrics.json").read_text())["evidence"]["execution"][
            "jobs"
        ][source_kind][str(version)]["kernel"]
    wait_for_source_publication(kernel)
    checkpoint_kind = dependency_checkpoint_kind(source_kind, version)
    kind = configure_checkpoint_notebook(
        EXPERIMENT, value, kernel, version, original_sha, kind=checkpoint_kind
    )
    write_config(value)
    command(["uv", "run", "ruff", "format", str(EXPERIMENT / f"{EXPERIMENT.name}_{kind}.py")])
    # Keep the notebook paired after formatting its canonical percent source.
    import jupytext

    canonical = EXPERIMENT / f"{EXPERIMENT.name}_{kind}.py"
    jupytext.write(jupytext.read(canonical), canonical.with_suffix(".ipynb"))
    return kind, original_sha


def preserve_dependency_part(
    output, version, *, source_kind="dependencies", completed_checkpoint=None
):
    kind, original_sha = prepare_dependency_checkpoint(output, version, source_kind=source_kind)
    copied = (
        finish_notebook(
            kind,
            completed_checkpoint["metadata"],
            completed_checkpoint["version"],
            terminal_confirmed=True,
        )
        if completed_checkpoint
        else run_notebook(kind)
    ) / "checkpoint"
    if hashlib.sha256((copied / "input_manifest.json").read_bytes()).hexdigest() != original_sha:
        raise ValueError("The immutable dependency checkpoint differs from its source")
    verify_checkpoint_receipt(copied, original_sha)
    metadata = json.loads((EXPERIMENT / "kaggle" / kind / "kernel-metadata.json").read_text())
    identifier = metadata["id"]
    nominal = f"/kaggle/input/notebooks/{identifier}/artifacts/checkpoint"
    value = config()
    for target in (
        "dependencies",
        "data",
        "inference",
        *value["external_data"].get("dependency_partitions", {}),
    ):
        attach_kernel(value, target, identifier)
    value["external_data"].setdefault("dependency_part_manifests", {})[nominal] = original_sha
    value["external_data"]["dependency_dirs"] = list(
        dict.fromkeys([*value["external_data"]["dependency_dirs"], nominal])
    )
    write_config(value)
    save(
        ARTIFACTS / "kaggle_metadata" / f"{source_kind}-v{version}-preserved.json",
        {
            "kernel": identifier,
            "manifest_sha256": original_sha,
        },
    )
    shutil.rmtree(copied.parent.parent)
    return identifier


def verify_checkpoint_receipt(directory, expected_sha):
    directory = Path(directory)
    if hashlib.sha256((directory / "input_manifest.json").read_bytes()).hexdigest() != expected_sha:
        raise ValueError("Checkpoint manifest changed")
    manifest = json.loads((directory / "input_manifest.json").read_text())
    receipt = json.loads((directory / "verification.json").read_text())
    if (
        receipt.get("all_files_verified") is not True
        or receipt.get("manifest_sha256") != expected_sha
        or receipt.get("verified_files") != len(manifest["files"])
    ):
        raise ValueError("Kaggle checkpoint file verification is incomplete")


def notebook_session_seconds(session_limit=12 * 3600, save_margin=600):
    """Use the Notebook time limit independently of the weekly GPU allowance."""
    if not 0 <= save_margin < session_limit:
        raise ValueError("Notebook session limit must exceed the checkpoint save margin")
    return session_limit


def quota_seconds(quota, multiplier, session_limit=12 * 3600, save_margin=600):
    """Compatibility for older launchers; quota and multiplier are informational only."""
    return notebook_session_seconds(session_limit, save_margin)


def gpu_preflight(value, kind):
    from kaggle.api.kaggle_api_extended import KaggleApi

    api = KaggleApi()
    api.authenticate()
    pages = api.competition_list_pages("gemma-4-developer-agent")
    guidance = next(page.content for page in pages if "accelerator" in page.name.lower())
    if "twice" not in guidance.lower() or "l4x4" not in guidance.lower():
        raise RuntimeError("Recheck the changed official L4 quota multiplier")
    quota = json.loads(kaggle("quota", "--format", "json").stdout)
    value["runtime"]["gpu_session_limit_seconds"] = notebook_session_seconds(
        value["runtime"]["notebook_time_limit_hours"] * 3600,
        value["training"]["deadline_margin_minutes"] * 60,
    )
    event(
        "gpu_preflight",
        kind=kind,
        resource="NvidiaL4",
        multiplier=2,
        quota=quota,
        official_guidance=guidance,
    )


def run_notebook(kind):
    if kind == "dependencies" or kind.startswith("deps_saved_"):
        execution = json.loads((EXPERIMENT / "metrics.json").read_text())["evidence"]["execution"]
        consumed = (
            execution.get("dependency_preparation", {}).get("consumed_versions", [])
            if kind == "dependencies"
            else []
        )
        pending = [
            row
            for version, row in execution.get("jobs", {}).get(kind, {}).items()
            if int(version) > max(consumed, default=0)
        ]
        if pending:
            latest = max(pending, key=lambda row: row["version"])
            if latest.get("outcome") != "failed":
                event(
                    "notebook_monitor_resumed",
                    kind=kind,
                    kernel=latest["metadata"]["id"],
                    version=latest["version"],
                )
                return finish_notebook(kind, latest["metadata"], latest["version"])
    metadata, version = start_notebook(kind)
    return finish_notebook(kind, metadata, version)


def start_notebook(kind):
    """Push one job without waiting, so independent Kaggle jobs can overlap."""
    from worker_inputs import build_worker_input_plan, check_input_limit

    value = config()
    if kind in value["external_data"].get("dependency_partitions", {}):
        state = json.loads((ARTIFACTS / "dependency_parallel_state.json").read_text())
        plan = build_worker_input_plan(
            value, kind, state["workers"][kind], ARTIFACTS / "kaggle_metadata"
        )
        value["external_data"].setdefault("dependency_worker_input_plans", {})[kind] = plan
        value["runtime"]["kaggle"][kind]["kernel_sources"] = plan["kernel_sources"]
        write_config(value)
        save(ARTIFACTS / "worker_input_plans" / f"{kind}.json", plan)
    if kind in {"train", "inference"}:
        gpu_preflight(value, kind)
        write_config(value)
    make("validate-exp")
    make("prepare-kaggle-notebooks", f"EXTRA_ARGS=--notebook {kind} --no-src --run-on-push")
    package = EXPERIMENT / "kaggle" / kind
    metadata = json.loads((package / "kernel-metadata.json").read_text())
    check_input_limit(metadata, value["runtime"]["kaggle_max_data_sources"])
    if metadata["is_private"] is not True:
        raise RuntimeError("Experiment notebooks must remain private")
    gpu = kind in {"train", "inference"}
    if (
        metadata["enable_gpu"] != gpu
        or metadata["enable_tpu"]
        or metadata["enable_internet"] != is_dependency_worker(kind)
    ):
        raise RuntimeError("Unexpected experiment runtime settings")
    if gpu and metadata.get("machine_shape") != "NvidiaL4":
        raise RuntimeError("The experiment requires L4 x 4")
    notes = EXPERIMENT / "SESSION_NOTES.md"
    preflight = (
        "\n- "
        + datetime.now(UTC).isoformat()
        + " push前確認: `"
        + kind
        + "` はprivate、"
        + ("L4×4" if gpu else "CPU、GPU/TPU無効")
        + "、internet="
        + str(metadata["enable_internet"])
        + "。入力・固定Dockerを生成metadataで確認。"
        + ("GPU quota確認済み。" if gpu else "GPU quota消費なし。")
        + "\n"
    )
    notes.write_text(
        notes.read_text().replace("## 次のアクション", preflight + "\n## 次のアクション", 1)
    )
    pushed = make("push-kaggle-notebook", "NOTEBOOK=" + kind)
    match = re.search(r"Kernel version (\d+) successfully pushed", pushed.stdout)
    if not match:
        raise RuntimeError("The kernel version was not confirmed")
    version = int(match.group(1))
    kernel = metadata["id"]
    event("notebook_started", kind=kind, kernel=kernel, version=version, metadata=metadata)
    verify_remote_metadata(kind, metadata, version)
    return metadata, version


def normalized_model_sources(sources):
    """Kaggle returns framework display case; keep model identity and version exact."""
    normalized = []
    for source in sources or []:
        parts = source.split("/")
        if len(parts) == 5:
            parts[2] = parts[2].casefold()
        normalized.append("/".join(parts))
    return sorted(normalized)


def metadata_mismatches(expected, actual):
    different = []
    for name in (
        "is_private",
        "enable_gpu",
        "enable_tpu",
        "enable_internet",
        "competition_sources",
        "docker_image",
        "dataset_sources",
        "kernel_sources",
        "model_sources",
    ):
        left, right = expected.get(name), actual.get(name)
        if name == "model_sources":
            left, right = normalized_model_sources(left), normalized_model_sources(right)
        elif name.endswith("_sources"):
            left, right = sorted(left or []), sorted(right or [])
        if left != right:
            different.append(name)
    return different


def wait_for_source_publication(kernel):
    """Cell completion/output download does not mean the source can be attached yet."""
    while True:
        state = kaggle_kernel_state(kernel)
        if state in {"COMPLETE", "COMPLETED"}:
            return
        if state in {"ERROR", "CANCELED", "CANCELLED"}:
            raise RuntimeError(f"Source kernel cannot be attached: {kernel} ({state})")
        save(
            ARTIFACTS / "execution_heartbeat.json",
            {
                "at": datetime.now(UTC).isoformat(),
                "process_id": os.getpid(),
                "stage": "waiting_for_source_publication",
                "kernel": kernel,
                "remote_status": state,
            },
        )
        time.sleep(config()["runtime"]["kaggle_log_retry_seconds"])


def verify_remote_metadata(kind, metadata, version):
    kernel = metadata["id"]
    gpu = kind in {"train", "inference"}
    receipt = ARTIFACTS / "kaggle_metadata" / f"{kind}-v{version}"
    policy = config()["runtime"]
    attempts = policy["kaggle_metadata_verify_attempts"]
    for attempt in range(attempts):
        try:
            kaggle("kernels", "pull", kernel, "-p", receipt, "-m")
        except RuntimeError as error:
            transient = any(
                marker in str(error)
                for marker in ("ConnectTimeout", "ReadTimeout", "ConnectionResetError")
            )
            if not transient or attempt + 1 == attempts:
                raise
            time.sleep(policy["kaggle_metadata_verify_retry_seconds"])
            continue
        remote = json.loads((receipt / "kernel-metadata.json").read_text())
        different = metadata_mismatches(metadata, remote)
        if not different:
            break
        if attempt + 1 == attempts:
            raise RuntimeError("Kaggle metadata mismatch: " + ", ".join(different))
        time.sleep(policy["kaggle_metadata_verify_retry_seconds"])
    if gpu and remote.get("machine_shape") != "NvidiaL4":
        raise RuntimeError("Kaggle did not confirm the requested L4 resource")


def finish_notebook(kind, metadata, version, *, terminal_confirmed=False):
    from kaggle_outputs import ArtifactsNotReady, download_artifacts

    value = config()
    kernel = metadata["id"]
    verify_remote_metadata(kind, metadata, version)
    log = ARTIFACTS / f"kaggle_{kind}_v{version}.log"
    output = ARTIFACTS / "kaggle_outputs" / f"{kind}-v{version}"
    subdirectory = {
        "dependencies": "task_dependencies",
        "data": "corpus",
        "train": "training",
        "inference": "comparison",
    }.get(kind, "checkpoint")
    if is_dependency_worker(kind):
        subdirectory = "task_dependencies"
    required = f"artifacts/{subdirectory}/input_manifest.json"
    selected = None
    if value["external_data"]["dependency_output_storage"] == "kernel" and (
        is_dependency_worker(kind) or kind.startswith("deps_saved_")
    ):
        selected = [required]
        if kind.startswith("deps_saved_"):
            selected.append(f"artifacts/{subdirectory}/verification.json")
    marker = "artifacts_download_complete" if selected is None else "selected_artifacts_complete"
    if (
        not all((output / name).is_file() for name in selected or [required])
        or not (output / marker).is_file()
    ):
        if terminal_confirmed:
            while True:
                try:
                    download_artifacts(
                        kernel, output, required_files=[required], selected_files=selected
                    )
                    break
                except ArtifactsNotReady:
                    time.sleep(value["runtime"]["kaggle_log_retry_seconds"])
        else:
            wait_notebook_artifacts(
                kind, kernel, version, log, output, required, selected_files=selected
            )
    event(
        "notebook_output_downloaded",
        kind=kind,
        kernel=kernel,
        version=version,
        output=str(output),
        log=str(log),
        download_scope="manifest_and_verification_only" if selected else "all_artifacts",
    )
    record(
        {
            f"execution.jobs.{kind}.{version}.outcome": "complete",
            f"execution.jobs.{kind}.{version}.download_scope": "manifest_and_verification_only"
            if selected
            else "all_artifacts",
        }
    )
    return output / "artifacts"


def monitor_notebook_log(kind, kernel, version, log):
    offset = log.stat().st_size if log.exists() else 0
    status_interval = config()["runtime"]["kaggle_log_status_interval_seconds"]
    next_status_check = time.monotonic() + status_interval
    with log.open("a") as stream:
        monitor = subprocess.Popen(
            ["uv", "run", "kaggle", "kernels", "logs", "-f", kernel],
            cwd=ROOT,
            env=ENV,
            stdout=stream,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        try:
            while monitor.poll() is None:
                save(
                    ARTIFACTS / "execution_heartbeat.json",
                    {
                        "at": datetime.now(UTC).isoformat(),
                        "process_id": os.getpid(),
                        "stage": "monitoring_kaggle",
                        "kind": kind,
                        "kernel": kernel,
                        "version": version,
                        "log": str(log),
                    },
                )
                try:
                    monitor.wait(timeout=30)
                except subprocess.TimeoutExpired:
                    if time.monotonic() >= next_status_check:
                        # SSE can remain open even after Kaggle has finished.
                        # A terminal API state releases the owned log reader;
                        # wait_notebook_artifacts still requires published files.
                        state = kaggle_kernel_state(kernel)
                        next_status_check = time.monotonic() + status_interval
                        if state in {"COMPLETE", "COMPLETED", "ERROR", "CANCELED", "CANCELLED"}:
                            break
                    continue
        finally:
            if monitor.poll() is None:
                try:
                    os.killpg(monitor.pid, signal.SIGTERM)
                    monitor.wait(timeout=10)
                except ProcessLookupError:
                    pass
                except subprocess.TimeoutExpired:
                    os.killpg(monitor.pid, signal.SIGKILL)
                    monitor.wait()
    with log.open() as stream:
        stream.seek(offset)
        return stream.read()


def notebook_finished_text(kind, text):
    if is_dependency_worker(kind):
        return '"dependency_execution_finished"' in text
    markers = {
        "dependencies": ('"dependency_execution_finished"',),
        "data": ('"teacher_rejections"',),
        "train": ('"serving_probability_check"', '"resume_required"'),
        "inference": ('"user_judgment": "pending"',),
    }.get(kind, ('"artifact_copy_finished": true',))
    return any(marker in text for marker in markers)


def kaggle_kernel_state(kernel):
    from kaggle.api.kaggle_api_extended import KaggleApi

    api = KaggleApi()
    api.authenticate()
    try:
        state = str(api.kernels_status(kernel).status).upper().rsplit(".", 1)[-1]
        return "CANCELED" if state == "CANCEL_ACKNOWLEDGED" else state
    except Exception:
        # The status endpoint sometimes returns 500. It is a fallback only.
        return "UNKNOWN"


def wait_notebook_artifacts(kind, kernel, version, log, output, required, *, selected_files=None):
    from kaggle_outputs import ArtifactsNotReady, download_artifacts

    while True:
        text = monitor_notebook_log(kind, kernel, version, log)
        if any(
            error in text
            for error in (
                "PapermillExecutionError",
                "OSError: [Errno 28]",
                "fatal: write error: No space left",
            )
        ):
            raise RuntimeError(f"Kaggle {kind} v{version} failed; inspect {log}")
        finished = notebook_finished_text(kind, text)
        if not finished:
            state = kaggle_kernel_state(kernel)
            if state in {"ERROR", "CANCELED", "CANCELLED"}:
                raise RuntimeError(f"Kaggle {kind} v{version} ended with {state}; inspect {log}")
            finished = state in {"COMPLETE", "COMPLETED"}
        if finished:
            save(
                ARTIFACTS / "execution_heartbeat.json",
                {
                    "at": datetime.now(UTC).isoformat(),
                    "process_id": os.getpid(),
                    "stage": "reading_completed_notebook_outputs",
                    "kind": kind,
                    "kernel": kernel,
                    "version": version,
                },
            )
            try:
                download_artifacts(
                    kernel, output, required_files=[required], selected_files=selected_files
                )
                return
            except ArtifactsNotReady:
                pass
        save(
            ARTIFACTS / "execution_heartbeat.json",
            {
                "at": datetime.now(UTC).isoformat(),
                "process_id": os.getpid(),
                "stage": "reconnecting_kaggle_logs",
                "kind": kind,
                "kernel": kernel,
                "version": version,
                "log": str(log),
            },
        )
        time.sleep(config()["runtime"]["kaggle_log_retry_seconds"])


@contextmanager
def execution_lock(path):
    # flock is released by the OS on exit, including SIGKILL/WSL termination.
    # A PID left in the file cannot prevent a later restart.
    with Path(path).open("a+") as stream:
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise RuntimeError("Another exp005 execution is active") from error
        stream.seek(0)
        stream.truncate()
        stream.write(str(os.getpid()))
        stream.flush()
        try:
            yield
        finally:
            stream.seek(0)
            stream.truncate()
            fcntl.flock(stream, fcntl.LOCK_UN)


def build_spec():
    metrics = json.loads((EXPERIMENT / "metrics.json").read_text())
    build = metrics["evidence"]["execution"]["build"]
    if not isinstance(build["version"], int) or not build["kernel"].startswith(OWNER + "/"):
        raise ValueError("A confirmed build kernel/version is required")
    return build["kernel"], build["version"]


class PreparationSupervisor:
    def __init__(self):
        self.children = []
        self.kernel, self.version = build_spec()
        self.log = ARTIFACTS / f"kaggle_build_v{self.version}.log"
        self.wheels = (
            ARTIFACTS / "kaggle_outputs" / f"build-v{self.version}" / "artifacts/training_wheels"
        )
        self.build_process = None
        self.build_verified = False

    def start(self, argv, log):
        with Path(log).open("a") as stream:
            process = subprocess.Popen(
                argv,
                cwd=ROOT,
                env=ENV,
                stdin=subprocess.DEVNULL,
                stdout=stream,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
        self.children.append(process)
        return process

    def start_build_monitor(self):
        if (self.wheels / "input_manifest.json").is_file():
            verify_manifest(self.wheels)
            self.build_verified = True
            return
        # Use the confirmed current version, never a failed historical log.
        self.log.write_text("")
        self.build_process = self.start(
            ["uv", "run", "kaggle", "kernels", "logs", "-f", self.kernel], self.log
        )

    def check_build(self):
        save(
            ARTIFACTS / "execution_heartbeat.json",
            {
                "at": datetime.now(UTC).isoformat(),
                "process_id": os.getpid(),
                "build_kernel": self.kernel,
                "build_version": self.version,
            },
        )
        if self.build_verified:
            return
        text = self.log.read_text()
        if "PapermillExecutionError" in text:
            raise RuntimeError(f"Build v{self.version} failed; inspect {self.log}")
        if self.build_process.poll() is not None:
            if self.build_process.returncode or "manifest_sha256" not in text:
                raise RuntimeError(f"Build/log stream ended without a verified result: {self.log}")
            downloaded = self.wheels.parents[1]
            kaggle("kernels", "output", self.kernel, "-p", downloaded)
            verify_manifest(self.wheels)
            self.build_verified = True
            event(
                "training_wheels_verified",
                kernel=self.kernel,
                version=self.version,
                output=str(self.wheels),
            )

    def run_step(self, script, log, *arguments):
        process = self.start(
            [
                "uv",
                "run",
                "python",
                str(EXPERIMENT / script),
                "--config",
                str(CONFIG_PATH),
                *map(str, arguments),
            ],
            log,
        )
        while process.poll() is None:
            self.check_build()
            time.sleep(30)
        if process.returncode:
            raise RuntimeError(f"{script} exited with {process.returncode}; inspect {log}")
        self.check_build()

    def close(self):
        for process in reversed(self.children):
            if process.poll() is None:
                try:
                    os.killpg(process.pid, signal.SIGTERM)
                    process.wait(timeout=10)
                except ProcessLookupError:
                    pass
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGKILL)
                    process.wait()


def wait_inputs():
    if config()["external_data"].get("dependency_execution") == "kaggle":
        return wait_kaggle_inputs()
    inputs = ARTIFACTS / "external_inputs"
    supervisor = PreparationSupervisor()
    event("preparing_inputs", kernel=supervisor.kernel, version=supervisor.version)
    record(
        {
            "execution.runner.state": "running",
            "execution.runner.process_id": os.getpid(),
            "execution.runner.stop_reason": None,
            "execution.stop_reason": None,
            "execution.input_preparation.state": "running",
        },
        status="running",
    )
    try:
        supervisor.start_build_monitor()
        manifest_path = inputs / "input_manifest.json"
        if not manifest_path.is_file():
            supervisor.run_step(
                "prepare_external_inputs.py",
                ARTIFACTS / "input_preparation.log",
                "--output",
                inputs,
            )
        if not manifest_path.is_file():
            raise RuntimeError("Input acquisition did not produce its manifest")
        verify_manifest(inputs)
        if not json.loads(manifest_path.read_text()).get("dependency_preparation_finished"):
            supervisor.run_step(
                "prepare_external_dependencies.py",
                ARTIFACTS / "dependency_preparation.log",
                "--inputs",
                inputs,
            )
        if not json.loads(manifest_path.read_text()).get("dependency_preparation_finished"):
            raise RuntimeError("Task dependency preparation did not finish")
        while not supervisor.build_verified:
            supervisor.check_build()
            time.sleep(30)
        wheels = supervisor.wheels
        verify_manifest(inputs)
    finally:
        supervisor.close()
    value = config()
    inputs_id = dataset(inputs, "exp005-external-inputs")
    wheels_id = dataset(wheels, "exp005-training-wheels")
    for kind in ("data", "train", "inference"):
        attach(value, kind, inputs_id)
    attach(value, "train", wheels_id)
    value["training"]["corpus_dir"] = mount("exp005-edit-corpus")
    value["comparison"]["corpus_dir"] = mount("exp005-edit-corpus")
    value["comparison"]["adapter_dir"] = mount("exp005-edit-adapter")
    write_config(value)


def wait_kaggle_inputs():
    record(
        {
            "execution.runner.state": "monitoring_kaggle",
            "execution.runner.process_id": os.getpid(),
            "execution.runner.stop_reason": None,
            "execution.stop_reason": None,
        },
        status="running",
    )
    execution = json.loads((EXPERIMENT / "metrics.json").read_text())["evidence"]["execution"]
    consumed = execution.get("dependency_preparation", {}).get("consumed_versions", [])
    previous = execution.get("dependency_preparation", {}).get("processed_issues", -1)
    while True:
        value = config()
        if execution.get("dependency_preparation", {}).get("finished"):
            break
        if (ARTIFACTS / "dependency_parallel_state.json").exists():
            break
        if value["external_data"].get("dependency_parallel_workers", 1) > 1:
            pending = [
                row
                for version, row in execution.get("jobs", {}).get("dependencies", {}).items()
                if int(version) > max(consumed, default=0)
            ]
            if not pending:
                break
        output = run_notebook("dependencies") / "task_dependencies"
        manifest = (
            json.loads((output / "input_manifest.json").read_text())
            if value["external_data"]["dependency_output_storage"] == "kernel"
            else verify_manifest(output)
        )
        if (
            manifest["preparation_source_sha256"]
            != value["external_data"]["dependency_preparation_source_sha256"]
        ):
            raise ValueError("Kaggle dependency implementation changed")
        if manifest["processed_issues"] <= previous and not manifest["execution_finished"]:
            raise RuntimeError(
                "Dependency preparation made no progress; inspect the saved checkpoint"
            )
        state = json.loads((ARTIFACTS / "execution_state.json").read_text())
        version = state["version"]
        if value["external_data"]["dependency_output_storage"] == "kernel":
            identifier = preserve_dependency_part(output, version)
        else:
            identifier = dataset(output, f"exp005-task-dependencies-{version:03d}")
            for kind in ("dependencies", "data", "inference"):
                attach(value, kind, identifier)
            value["external_data"]["dependency_dirs"] = list(
                dict.fromkeys(
                    [*value["external_data"]["dependency_dirs"], mount(identifier.split("/", 1)[1])]
                )
            )
            write_config(value)
        consumed.append(version)
        previous = manifest["processed_issues"]
        execution["dependency_preparation"] = {
            "consumed_versions": consumed,
            "processed_issues": previous,
            "total_issues": manifest["total_issues"],
            "finished": manifest["execution_finished"],
        }
        record({"execution.dependency_preparation": execution["dependency_preparation"]})
        save(ARTIFACTS / "kaggle_metadata" / f"dependencies-v{version}-manifest.json", manifest)
        shutil.rmtree(output.parent.parent)
        if manifest["execution_finished"]:
            break
        if value["external_data"].get("dependency_parallel_workers", 1) > 1:
            break
    if config()["external_data"].get("dependency_parallel_workers", 1) > 1 and not execution.get(
        "dependency_preparation", {}
    ).get("finished"):
        from parallel_dependencies import run_parallel_dependencies

        # The running unpartitioned part is preserved before dispatching workers.
        # Future restarts must enter the parallel dispatcher directly.
        run_parallel_dependencies()
    kernel, build_version = build_spec()
    wheels = ARTIFACTS / "kaggle_outputs" / f"build-v{build_version}" / "artifacts/training_wheels"
    verify_manifest(wheels)
    value = config()
    attach(value, "train", dataset(wheels, "exp005-training-wheels"))
    value["training"]["corpus_dir"] = mount("exp005-edit-corpus")
    value["comparison"]["corpus_dir"] = mount("exp005-edit-corpus")
    value["comparison"]["adapter_dir"] = mount("exp005-edit-adapter")
    write_config(value)


def main():
    wait_inputs()
    last_count = -1
    while True:
        corpus = run_notebook("data") / "corpus"
        manifest = verify_manifest(corpus)
        if manifest["processed_issues"] <= last_count:
            raise RuntimeError("Corpus preparation made no additional progress")
        last_count = manifest["processed_issues"]
        corpus_id = dataset(corpus, "exp005-edit-corpus")
        value = config()
        if manifest["execution_finished"]:
            if not (corpus / "train.jsonl").stat().st_size:
                raise RuntimeError("No valid training examples; inspect environment_audits.json")
            if not any(
                row["split"] == "confirm"
                for row in json.loads((corpus / "eligible_tasks.json").read_text())
            ):
                raise RuntimeError("No environment-verified confirmation tasks")
            attach(value, "train", corpus_id)
            attach(value, "inference", corpus_id)
            write_config(value)
            break
        value["external_data"]["resume_dir"] = mount("exp005-edit-corpus")
        attach(value, "data", corpus_id)
        write_config(value)
    while True:
        trained = run_notebook("train") / "training"
        value = config()
        if (trained / "adapter_manifest.json").is_file():
            runtime = json.loads((trained / "runtime.json").read_text())
            record(
                {
                    "training": runtime,
                    "kaggle.resource": "NvidiaL4",
                    "kaggle.gpus": [
                        {"name": row["name"], "memory_total_mib": row["memory_mib"]}
                        for row in runtime["gpus"]
                    ],
                }
            )
            adapter = ARTIFACTS / "adapter_dataset"
            adapter.mkdir(exist_ok=True)
            for name in (
                "adapter_model.safetensors",
                "adapter_config.json",
                "adapter_manifest.json",
            ):
                shutil.copy2(trained / name, adapter / name)
            attach(value, "inference", dataset(adapter, "exp005-edit-adapter"))
            write_config(value)
            break
        partial = json.loads((trained / "resume_required.json").read_text())
        state_id = dataset(trained, "exp005-training-state")
        value["training"]["resume_from"] = (
            mount("exp005-training-state") + "/" + partial["resume_checkpoint"]
        )
        attach(value, "train", state_id)
        write_config(value)
    while True:
        comparison = run_notebook("inference") / "comparison"
        readouts = json.loads((comparison / "paired_results.json").read_text())
        if not readouts[-1].get("partial"):
            if not all(
                row[scope]["execution_complete"]
                for row in readouts
                for scope in ("public", "external")
            ):
                raise RuntimeError("Evaluation errors remain; inspect paired_results.json")
            event("comparison_finished_user_judgment_pending", readouts=readouts)
            record(
                {
                    "paired_evaluation": {
                        "readouts": readouts,
                        "output": str(comparison),
                        "user_judgment": "pending",
                    }
                },
                status="debug_completed",
            )
            result = EXPERIMENT / "result.md"
            result.write_text(
                result.read_text() + "\n## 今回の実行結果\n\n"
                "学習と比較を実行した。数値と実行証拠は"
                "[metrics.json](metrics.json)の`evidence.paired_evaluation`、"
                "時系列は[SESSION_NOTES.md](SESSION_NOTES.md)を参照する。"
                "採否・完了の判断はユーザー確認待ち。\n"
            )
            return
        state_id = dataset(comparison, "exp005-evaluation-state")
        value = config()
        value["runtime"]["resume_dir"] = mount("exp005-evaluation-state")
        attach(value, "inference", state_id)
        write_config(value)


def execute():
    with execution_lock(ARTIFACTS / "execution.lock"):
        try:
            main()
        except Exception as error:
            event("execution_stopped", error=str(error))
            record(
                {"execution.stop_reason": str(error), "execution.runner.state": "stopped"},
                status="failed",
            )
            raise


def interrupted(signum, frame):
    raise InterruptedError(f"Execution interrupted by signal {signum}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--detach", action="store_true", help="Run independently of the interactive command session"
    )
    arguments = parser.parse_args()
    if arguments.detach:
        with (ARTIFACTS / "execution.log").open("a") as stream:
            process = subprocess.Popen(
                ["uv", "run", "python", str(Path(__file__).resolve())],
                cwd=ROOT,
                env=ENV,
                stdin=subprocess.DEVNULL,
                stdout=stream,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
        print(
            json.dumps(
                {
                    "started_process_group": process.pid,
                    "state": str(ARTIFACTS / "execution_state.json"),
                }
            )
        )
    else:
        signal.signal(signal.SIGTERM, interrupted)
        signal.signal(signal.SIGINT, interrupted)
        execute()
