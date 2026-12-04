"""Prepare and record the authorized v10 parser-remedy continuation."""

import argparse
import ast
import base64
import copy
import hashlib
import io
import json
import re
import runpy
import tempfile
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp004_budget_control_local_edit"
DEST = EXP / "artifacts/deployment/inference_v10"
KERNEL = "kentookumura/exp004-budget-control-local-edit-inference"
RUN = "inference_v10_full_generation_v6_parser_guard"
SOURCE = EXP / f"{EXP.name}_inference.py"
CONFIG = EXP / "config.yaml"
METRICS = EXP / "metrics.json"
PACKAGE = EXP / "kaggle/inference"
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("action", choices=["prepare", "package", "launch", "progress"])
parser.add_argument("--log", type=Path, default=Path("/tmp/exp004-inference-v10-live.log"))
args = parser.parse_args()
config = yaml.safe_load(CONFIG.read_text())
metrics = json.loads(METRICS.read_text())
now = datetime.now(UTC)
DEST.mkdir(parents=True, exist_ok=True)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def cells(path):
    return [(cell["cell_type"], "".join(cell["source"])) for cell in json.loads(path.read_text())["cells"]]


def bootstrap(path):
    tree = ast.parse(cells(path)[0][1])
    value = next(ast.literal_eval(node.value) for node in tree.body if isinstance(node, ast.Assign)
                 and any(getattr(target, "id", "") == "_KAGGLE_SUPPORT_ZIP_B64" for target in node.targets))
    with zipfile.ZipFile(io.BytesIO(base64.b64decode(value))) as archive:
        return {name: archive.read(name) for name in archive.namelist()}


if args.action == "prepare":
    assert RUN not in metrics["evidence"]["execution_runs"]
    proof = metrics["evidence"]["parser_stop_remedy"]
    assert proof["local_validation_passed"] and proof["tests_passed"] == 126
    for name, digest in proof["source_sha256"].items():
        if name not in {SOURCE.name, SOURCE.with_suffix(".ipynb").name, "config.yaml"}:
            assert sha(EXP / name) == digest, name
    with zipfile.ZipFile(EXP / "assets/execution_full_generation_v6_parser_guard_source.zip") as archive:
        def functions(raw):
            return {node.name: ast.dump(node) for node in ast.parse(raw).body
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
        before = functions(archive.read(SOURCE.name))
        after = functions(SOURCE.read_bytes())
        assert before.keys() == after.keys()
        assert sorted(name for name in before if before[name] != after[name]) == [
            "restore_resume_archive", "session_task_start_deadline"]
    assert config["runtime"]["session_budget_seconds"] is None
    assert config["runtime"]["session_stop_margin_seconds"] == 0
    checkpoint = config["runtime"]["resume_checkpoint"]
    assert checkpoint["kernel_version"] == 9 and checkpoint["preserved_finished_tasks"] == 17
    assert sha(EXP / "artifacts/resume_full_v6_v9.zip") == checkpoint["archive_sha256"]
    remote = Path("/tmp/kaggle-pull/exp004-after-push400")
    metadata = json.loads((remote / "kernel-metadata.json").read_text())
    assert metadata["id"] == KERNEL
    previous = bootstrap(remote / metadata["code_file"])
    prior_run = metrics["evidence"]["execution_runs"]["inference_v9_full_generation_v6_resume"]
    assert hashlib.sha256(previous[SOURCE.name]).hexdigest() == prior_run["source_sha256"]
    quota = json.loads(Path("/tmp/exp004-v10-quota.json").read_text())
    gpu = next(row for row in quota if row["resource"] == "GPU")
    assert float(gpu["remaining"].removesuffix("h")) > 0
    checkpoint["archive"] = None
    checkpoint["dataset_dir"] = "/kaggle/input/datasets/kentookumura/gemma4-exp004-resume-v9"
    checkpoint["file_inventory"] = "assets/resume_dataset_v9_sha256.json"
    checkpoint["file_inventory_sha256"] = sha(EXP / checkpoint["file_inventory"])
    dataset_proof = json.loads((EXP / "artifacts/resume_dataset_v9_verification.json").read_text())
    assert dataset_proof["is_private"] and dataset_proof["current_version_number"] == 1
    assert sha(Path("/tmp/exp004-v9-resume-manifest/manifest.json")) == checkpoint["manifest_sha256"]
    inference = config["runtime"]["kaggle"]["inference"]
    inference["bootstrap_dependency_files"] = []
    if checkpoint["file_inventory"] not in inference["bootstrap_files"]:
        inference["bootstrap_files"] = [*inference["bootstrap_files"], checkpoint["file_inventory"]]
    dataset = "kentookumura/gemma4-exp004-resume-v9/1"
    if dataset not in inference["dataset_sources"]:
        inference["dataset_sources"].append(dataset)
    CONFIG.write_text(yaml.safe_dump(config, allow_unicode=True, sort_keys=False, width=1000))
    nb = runpy.run_path(str(SOURCE), run_name="unlimited_dataset_resume_preflight")
    old_root = EXP / "artifacts/kaggle_inference_v9/artifacts/full_generation_v6/budget_control_local_edit"
    old_manifest = json.loads((old_root / "manifest.json").read_text())
    local_config = copy.deepcopy(config)
    local_config["runtime"]["resume_checkpoint"]["dataset_dir"] = str(old_root)
    restored = nb["restore_resume_archive"](local_config, EXP)
    assert restored == str(old_root)
    with tempfile.TemporaryDirectory(dir="/tmp") as temporary:
        contract = copy.deepcopy(old_manifest["contract"])
        contract.update(source_sha256=sha(SOURCE), config_sha256="unlimited-dataset-resume",
                        parser_progress_guard=checkpoint["parser_progress_guard"])
        nb["initialize_checkpoint"](temporary, contract, restored, checkpoint)
        assert nb["validate_checkpoint"](temporary) == nb["validate_checkpoint"](old_root)
    resource = {
        "observed_at": now.isoformat(), "quota": quota, "resource": "NvidiaL4",
        "l4_quota_multiplier": 2, "quota_refresh_timezone": "not supplied by API",
        "accelerator_source": "https://www.kaggle.com/competitions/gemma-4-developer-agent/overview/upgraded-accelerators",
        "accelerator_source_rechecked": True, "session_budget_seconds": None,
        "session_stop_margin_seconds": config["runtime"]["session_stop_margin_seconds"],
        "candidate_sessions": 1, "additional_control_sessions": 0,
        "preserved_finished_tasks": 17, "new_tasks": 112,
        "canonical_existing_kernel_verified": True, "previous_source_matches_v9": True,
        "validation_source_sha256": sha(SOURCE),
        "session_time_limit_disabled_by_user": True,
        "resume_distribution": "private_dataset_version_1",
        "dataset_id": dataset,
        "all_dataset_files_verified_locally": dataset_proof["files_pinned"],
        "restored_checkpoint_identical": True,
        "downloaded_dataset_manifest_verified": True,
    }
    metrics["evidence"]["execution_resource_v10_failed_push"] = metrics["evidence"].get("execution_resource_before_v10")
    metrics["evidence"]["execution_resource_before_v10"] = resource
    save(METRICS, metrics)
    old_resource = DEST / "resource_preflight.json"
    if old_resource.exists() and not (DEST / "resource_preflight_attempt_400.json").exists():
        (DEST / "resource_preflight_attempt_400.json").write_bytes(old_resource.read_bytes())
    save(old_resource, resource)
    with (EXP / "SESSION_NOTES.md").open("a") as handle:
        handle.write(
            "\n### セッション上限なし・外部checkpointへの変更\n\n"
            f"- {now.astimezone(ZoneInfo('Asia/Tokyo')).isoformat()}: 依頼「Kaggleで再実行してください」。候補1構成・未開始112課題・各初回1attemptを継続し、既存17課題を保持する。対照の追加生成なし、学習なし、公式submissionなし。\n"
            f"- quota: GPU used {gpu['used']}、remaining {gpu['remaining']}、total {gpu['total']}、refreshAt {gpu['refreshAt']}（APIはtimezoneを返していない）。消費倍率2倍は記録だけに用い、ユーザーの「セッション上限は設定しないでください」に従って独自の時間停止を無効化した。課題予算は保持。\n"
            "- 最初のpushはSaveKernel HTTP 400。pull後もversion 9のsource・ERRORのままで、新規実行開始なし。Notebookは約6.36MB、埋込みarchiveは約3.96MBだった。容量を抑えるためarchive全体を同じSHAの非公開Datasetへ分離し、同じkernel id/titleを明示して再送する。HTTP本文は取得しておらず、400の詳細理由は未確定。\n"
            "- parser修正・agent・生成・採点は維持。追加変更は時間停止の無効化と外部archiveのmount解決だけ。\n"
        )
    print(json.dumps(resource))

elif args.action == "package":
    metadata = json.loads((PACKAGE / "kernel-metadata.json").read_text())
    assert metadata["id"] == KERNEL and metadata["machine_shape"] == "NvidiaL4"
    assert metadata["enable_gpu"] and metadata["run_on_push"] and metadata["is_private"]
    assert not metadata["enable_internet"] and not metadata["enable_tpu"]
    assert metadata["competition_sources"] == ["gemma-4-developer-agent"]
    packed = bootstrap(PACKAGE / metadata["code_file"])
    names = ["config.yaml", SOURCE.name, "raw_call_capture.py", "server_failure_capture.py",
             "parser_progress_guard.py", "compare_runs.py", "prepare_notebooks.py",
             "skill/SKILL.md", "skill/scripts/control.py", "skill/assets/editor.py", "assets/parent_config.yaml"]
    for name in names:
        assert packed[name] == (EXP / name).read_bytes(), name
    checkpoint = config["runtime"]["resume_checkpoint"]
    assert checkpoint["archive"] is None and checkpoint["dataset_dir"].startswith("/kaggle/input/")
    assert packed[checkpoint["file_inventory"]] == (EXP / checkpoint["file_inventory"]).read_bytes()
    assert not any(name.endswith("full_generation_v6_v9.zip") for name in packed)
    assert sha(EXP / "artifacts/resume_dataset_v9/full_generation_v6_v9.zip") == checkpoint["archive_sha256"]
    assert (PACKAGE / metadata["code_file"]).stat().st_size < 1_000_000
    archive_path = EXP / "assets/execution_full_generation_v6_parser_guard_unlimited_source.zip"
    with zipfile.ZipFile(archive_path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in names + [checkpoint["file_inventory"], "assets/parser_nonprogress_v9.json", "assets/vllm_gemma4_tool_parser_v0.19.1.py.txt"]:
            archive.write(EXP / name, name)
    proof = {
        "observed_at": now.isoformat(), "metadata": metadata,
        "source_sha256": sha(SOURCE), "config_sha256": sha(CONFIG),
        "notebook_sha256": sha(PACKAGE / metadata["code_file"]),
        "source_archive": str(archive_path.relative_to(EXP)), "source_archive_sha256": sha(archive_path),
        "resume_archive_sha256": checkpoint["archive_sha256"],
        "guard": config["runtime"]["server_failure_capture"]["parser_progress_guard"],
    }
    old_proof = DEST / "package_preflight.json"
    if old_proof.exists() and not (DEST / "package_preflight_attempt_400.json").exists():
        (DEST / "package_preflight_attempt_400.json").write_bytes(old_proof.read_bytes())
    save(old_proof, proof)
    print(json.dumps({"package_verified": True, "source_sha256": proof["source_sha256"]}))

elif args.action == "launch":
    from kaggle import api

    push_log = Path("/tmp/exp004-inference-v10-push.log").read_text()
    assert re.search(r"Kernel version 10 successfully pushed", push_log)
    remote = Path("/tmp/kaggle-pull/exp004-inference-v10")
    metadata = json.loads((remote / "kernel-metadata.json").read_text())
    local = json.loads((PACKAGE / "kernel-metadata.json").read_text())
    assert cells(remote / metadata["code_file"]) == cells(PACKAGE / local["code_file"])
    for key in ("id", "machine_shape", "enable_gpu", "enable_internet", "competition_sources", "model_sources", "docker_image"):
        assert local[key] == metadata[key], key
    proof = json.loads((DEST / "package_preflight.json").read_text())
    assert sha(SOURCE) == proof["source_sha256"] and sha(CONFIG) == proof["config_sha256"]
    for path in (remote / metadata["code_file"], remote / "kernel-metadata.json", CONFIG):
        (DEST / path.name).write_bytes(path.read_bytes())
    worker = str(api.kernels_status(KERNEL).status).split(".")[-1]
    run = {
        "kernel_id": KERNEL, "kernel_version": 10, "generation_revision": "v6",
        "observed_at": now.isoformat(), "worker_status": worker,
        **{key: proof[key] for key in ("source_sha256", "config_sha256", "source_archive", "source_archive_sha256", "resume_archive_sha256")},
        "resume_kernel_version": 9, "preserved_finished_tasks": 17, "new_tasks": 112,
        "denominator": 129, "resource": "NvidiaL4", "internet_enabled": False,
        "session_budget_seconds": config["runtime"]["session_budget_seconds"],
        "session_stop_margin_seconds": config["runtime"]["session_stop_margin_seconds"],
        "session_time_limit_disabled_by_user": True,
        "resume_dataset": "kentookumura/gemma4-exp004-resume-v9/1",
        "additional_validation": {
            "tests_passed": 19, "tests_deselected": 114,
            "selection": "session_limit or notebooks_are_selfcontained or resume or runtime_requires_guard",
            "check_exp_passed": True, "strict_validation_passed": True,
        },
        "additional_control_generation": False, "pulled_source_cells_match": True,
        "pulled_metadata_match": True, "failure_capture_enabled": True,
        "parser_progress_guard": proof["guard"], "parser_progress_guard_installed_observed": False,
        "model_generation_started": False, "notebook_runtime_seconds": None,
        "deployment_evidence": str(DEST.relative_to(EXP)),
    }
    metrics["status"] = "failed" if worker in {"ERROR", "CANCELLED"} else "running"
    metrics["evidence"]["execution_runs"][RUN] = run
    metrics["evidence"]["full_generation_v6"]["current_run"] = RUN
    metrics["evidence"]["parser_stop_remedy"]["new_kaggle_run_started"] = True
    save(METRICS, metrics)
    print(json.dumps(run))

else:
    log_path = args.log
    log = log_path.read_text()
    rows = {}
    gpus = []
    for line in log.splitlines():
        if line.startswith('{"gpus":'):
            gpus = json.loads(line)["gpus"]
        elif line.startswith('{"instance_id":'):
            row = json.loads(line)
            rows[row["instance_id"]] = row
    started = list(dict.fromkeys(re.findall(r"\[\d+/129\] budget_control_local_edit: (\S+)", log)))
    retained = list(dict.fromkeys(re.findall(r"^(\S+): retain first attempt finished$", log, re.M)))
    previous = json.loads((EXP / "artifacts/kaggle_inference_v9/artifacts/full_generation_v6/budget_control_local_edit/task_results.json").read_text())
    expected = [row["instance_id"] for row in previous if row["state"] == "finished"]
    assert retained == expected[:len(retained)]
    assert not set(retained) & set(started)
    if started:
        assert len(retained) == 17 and started[0] == "requests_7205"
    progress = {
        "observed_at": now.isoformat(), "gpus": gpus, "retained_task_ids": retained,
        "retained_first_tasks_observed": retained == expected, "started_task_ids": started,
        "new_finished_task_ids": list(rows), "model_generation_started": bool(started),
        "new_task_results": list(rows.values()),
        "new_resolved_tasks": sum(row.get("resolved") is True for row in rows.values()),
        "capture_installed_observed": "Raw capture plugin installed" in log,
        "parser_progress_guard_installed_observed": "Parser progress guard installed" in log,
        "shared_server_failure_in_log": "Shared model server is unavailable" in log,
        "source_log_sha256": sha(log_path),
    }
    run = metrics["evidence"]["execution_runs"][RUN]
    run.update(progress)
    if gpus:
        metrics["evidence"].setdefault("kaggle", {}).update(kernel_id=KERNEL, kernel_version=10, resource="NvidiaL4", gpus=gpus)
    metrics["evidence"]["parser_stop_remedy"]["kaggle_parser_guard_verified"] = progress["parser_progress_guard_installed_observed"]
    save(DEST / "startup_progress.json", progress)
    save(METRICS, metrics)
    print(json.dumps(progress))
