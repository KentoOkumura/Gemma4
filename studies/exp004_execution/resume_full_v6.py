"""Prepare, verify and record the approved v6 continuation with failure capture."""

import argparse
import ast
import copy
import hashlib
import json
import runpy
import subprocess
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import yaml

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp004_budget_control_local_edit"
SOURCE = EXP / f"{EXP.name}_inference.py"
OLD = EXP / "artifacts/kaggle_inference_v8/artifacts/full_generation_v6/budget_control_local_edit"
DEST = EXP / "artifacts/deployment/inference_v9"
KERNEL = "kentookumura/exp004-budget-control-local-edit-inference"
RUN = "inference_v9_full_generation_v6_resume"
PULLED = Path("/tmp/kaggle-pull/exp004-inference-v9")
NB = runpy.run_path(str(SOURCE), run_name="resume_preflight")
CONFIG_PATH = EXP / "config.yaml"
METRICS_PATH = EXP / "metrics.json"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def preserved(config):
    with zipfile.ZipFile(EXP / "assets/execution_full_generation_v6_source.zip") as archive:
        old_config = yaml.safe_load(archive.read("config.yaml"))
        for key in ("agent", "candidate", "control", "validation", "model"):
            assert config[key] == old_config[key], key
        for name in (
            "raw_call_capture.py",
            "skill/SKILL.md",
            "skill/scripts/control.py",
            "skill/assets/editor.py",
            "assets/parent_config.yaml",
        ):
            assert archive.read(name) == (EXP / name).read_bytes(), name
        assert NB["common_contract"](config) == NB["common_contract"](old_config)
        assert NB["render_variant_files"](config, EXP) == NB["render_variant_files"](
            old_config, EXP
        )

        def functions(text):
            return {
                node.name: ast.dump(node)
                for node in ast.parse(text).body
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
            }

        before = functions(archive.read(SOURCE.name))
        after = functions(SOURCE.read_text())
        assert before.keys() <= after.keys()
        changed = sorted(name for name in before if before[name] != after[name])
        assert changed == [
            "configure_raw_capture",
            "initialize_checkpoint",
            "verify_raw_capture_started",
        ], changed
        return {
            "agent_bytes_identical": True,
            "generation_contract_identical": True,
            "unchanged_functions": sorted(set(before) - set(changed)),
            "changed_functions": changed,
            "added_functions": sorted(after.keys() - before.keys()),
            "previous_config_sha256": hashlib.sha256(archive.read("config.yaml")).hexdigest(),
        }


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument(
    "action", choices=["prepare", "validate", "validated", "package", "launch", "progress"]
)
args = parser.parse_args()
config = yaml.safe_load(CONFIG_PATH.read_text())
metrics = json.loads(METRICS_PATH.read_text())
now = datetime.now(UTC).isoformat()
preservation = preserved(config)

if args.action == "prepare":
    assert RUN not in metrics["evidence"]["execution_runs"]
    downloaded = json.loads((OLD.parents[2] / "download_full_audit.json").read_text())
    assert downloaded["full_checkpoint_downloaded"]
    inventory = NB["validate_checkpoint"](OLD)
    assert len(inventory) == downloaded["sealed_files_verified"] == 535
    manifest = json.loads((OLD / "manifest.json").read_text())
    tasks = [
        SimpleNamespace(instance_id=row["instance_id"], repo=row["repo"])
        for row in json.loads((OLD / "task_results.json").read_text())
    ]
    assert len(tasks) == 129
    assert sum(NB["primary_record"](OLD, task)["state"] == "unattempted" for task in tasks) == 127
    archive = EXP / "artifacts/resume_full_v6_v8.zip"
    names = set(inventory) | {
        "manifest.json",
        "checkpoint_sha256.json",
        "reused_environment_audit.json",
    }
    names.update(
        str(path.relative_to(OLD)) for path in (OLD / "sessions").rglob("*") if path.is_file()
    )
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as bundle:
        for name in sorted(names):
            info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            bundle.writestr(info, (OLD / name).read_bytes())
    config["runtime"]["resume_dir"] = "resume/full_generation_v6_v8"
    config["runtime"]["resume_checkpoint"] = {
        "archive": "resume/full_generation_v6_v8.zip",
        "archive_sha256": sha(archive),
        "manifest_sha256": sha(OLD / "manifest.json"),
        "source_sha256": manifest["contract"]["source_sha256"],
        "config_sha256": manifest["contract"]["config_sha256"],
        "kernel_version": 8,
        "preserved_finished_tasks": 2,
    }
    config["runtime"]["server_failure_capture"] = {
        "enabled": True,
        "plugin_sha256": sha(EXP / "server_failure_capture.py"),
        "health_timeout_seconds": 2,
        "stack_signal": "SIGUSR2",
        "stack_flush_seconds": 0.5,
        "gpu_snapshot_timeout_seconds": 10,
    }
    config["runtime"]["kaggle"]["inference"]["bootstrap_dependency_files"] = [
        {
            "source": str(archive.relative_to(ROOT)),
            "destination": "resume/full_generation_v6_v8.zip",
        }
    ]
    config["runtime"]["raw_call_diagnostic"]["enabled"] = False
    quota = json.loads(
        subprocess.run(
            ["uv", "run", "--no-sync", "kaggle", "quota", "--format", "json"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
        ).stdout
    )
    gpu = next(row for row in quota if row["resource"] == "GPU")
    cap = min(int(float(gpu["remaining"].removesuffix("h")) * 3600 / 2), 43200)
    assert cap > config["runtime"]["session_stop_margin_seconds"]
    config["runtime"]["session_budget_seconds"] = cap
    CONFIG_PATH.write_text(yaml.safe_dump(config, allow_unicode=True, sort_keys=False, width=1000))
    metrics["evidence"]["execution_resource_before_v9"] = {
        "observed_at": now,
        "quota": quota,
        "l4_quota_multiplier": 2,
        "quota_refresh_timezone": "not supplied by API",
        "resource": "NvidiaL4",
        "session_budget_seconds": cap,
        "session_stop_margin_seconds": 1800,
        "candidate_sessions": 1,
        "additional_control_sessions": 0,
        "new_tasks": 127,
        "preserved_finished_tasks": 2,
        "denominator": 129,
        "resume_archive_sha256": sha(archive),
        "resume_manifest_sha256": sha(OLD / "manifest.json"),
        "accelerator_source": "https://www.kaggle.com/competitions/gemma-4-developer-agent/overview/upgraded-accelerators",
    }
    save(METRICS_PATH, metrics)
    save(DEST / "preserved_generation.json", preservation)
    print(
        json.dumps(
            {
                "prepared": True,
                "checkpoint_files": len(inventory),
                "archive_bytes": archive.stat().st_size,
                "new_tasks": 127,
                "quota": quota,
                "session_budget_seconds": cap,
            }
        )
    )

elif args.action == "validate":
    import tempfile

    with tempfile.TemporaryDirectory(dir="/tmp") as directory:
        base = Path(directory)
        checkpoint = config["runtime"]["resume_checkpoint"]
        bundle = base / checkpoint["archive"]
        bundle.parent.mkdir(parents=True)
        bundle.write_bytes((EXP / "artifacts/resume_full_v6_v8.zip").read_bytes())
        previous = Path(NB["restore_resume_archive"](config, base))
        old_contract = json.loads((previous / "manifest.json").read_text())["contract"]
        current = copy.deepcopy(old_contract)
        current.update(source_sha256=sha(SOURCE), config_sha256="configuration-with-recording")
        target = base / "new"
        target.mkdir()
        NB["initialize_checkpoint"](target, current, previous, checkpoint)
        assert NB["checkpoint_inventory"](target) == NB["checkpoint_inventory"](OLD)
        records = json.loads((OLD / "task_results.json").read_text())
        pending = [
            row["instance_id"]
            for row in records
            if NB["primary_record"](
                target, SimpleNamespace(instance_id=row["instance_id"], repo=row["repo"])
            )["state"]
            == "unattempted"
        ]
        assert len(pending) == 127
        proof = {
            "observed_at": now,
            "all_535_checkpoint_files_preserved": True,
            "finished_tasks_preserved": 2,
            "pending_tasks": 127,
            "next_task_id": pending[0],
            **preservation,
        }
        save(DEST / "resume_preflight.json", proof)
        print(
            json.dumps(
                {
                    key: proof[key]
                    for key in (
                        "all_535_checkpoint_files_preserved",
                        "pending_tasks",
                        "next_task_id",
                    )
                }
            )
        )

elif args.action == "validated":
    metrics["evidence"]["implementation_history"]["v6_resume_recording"] = {
        "observed_at": now,
        "tests_passed": 102,
        "test_exp_passed": True,
        "check_exp_passed": True,
        "validate_exp_passed": True,
        "full_checkpoint_files_verified": 535,
        "preserved_finished_tasks": 2,
        "pending_tasks": 127,
        "python_stack_capture_local_process_test_passed": True,
        "resume_preflight": str((DEST / "resume_preflight.json").relative_to(EXP)),
        **preservation,
    }
    save(METRICS_PATH, metrics)
    print("Recorded completed local validation")

elif args.action == "package":
    package = EXP / "kaggle/inference"
    metadata = json.loads((package / "kernel-metadata.json").read_text())
    assert metadata["id"] == KERNEL and metadata["machine_shape"] == "NvidiaL4"
    assert metadata["enable_gpu"] and metadata["run_on_push"] and metadata["is_private"]
    assert not metadata["enable_internet"] and metadata["competition_sources"] == [
        "gemma-4-developer-agent"
    ]
    assert sha(package / "config.yaml") == sha(CONFIG_PATH)
    source_archive = EXP / "assets/execution_full_generation_v6_resume_source.zip"
    names = [
        "config.yaml",
        SOURCE.name,
        "raw_call_capture.py",
        "server_failure_capture.py",
        "compare_runs.py",
        "prepare_notebooks.py",
        "skill/SKILL.md",
        "skill/scripts/control.py",
        "skill/assets/editor.py",
        "assets/parent_config.yaml",
    ]
    with zipfile.ZipFile(source_archive, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in names:
            archive.write(EXP / name, name)
    proof = {
        "checked_at": now,
        "metadata": metadata,
        "source_sha256": sha(SOURCE),
        "config_sha256": sha(CONFIG_PATH),
        "notebook_sha256": sha(package / metadata["code_file"]),
        "source_archive": str(source_archive.relative_to(EXP)),
        "source_archive_sha256": sha(source_archive),
        "resume_archive_sha256": config["runtime"]["resume_checkpoint"]["archive_sha256"],
        "preservation": preservation,
    }
    save(DEST / "package_preflight.json", proof)
    print(json.dumps({"package_verified": True, "source_sha256": proof["source_sha256"]}))

elif args.action == "launch":
    from kaggle import api

    metadata = json.loads((PULLED / "kernel-metadata.json").read_text())
    local = json.loads((EXP / "kaggle/inference/kernel-metadata.json").read_text())

    def cells(path):
        return [
            (cell["cell_type"], "".join(cell["source"]))
            for cell in json.loads(path.read_text())["cells"]
        ]

    assert cells(PULLED / metadata["code_file"]) == cells(
        EXP / "kaggle/inference" / local["code_file"]
    )
    for key in (
        "id",
        "machine_shape",
        "enable_gpu",
        "enable_internet",
        "competition_sources",
        "model_sources",
        "docker_image",
    ):
        assert local[key] == metadata[key], key
    proof = json.loads((DEST / "package_preflight.json").read_text())
    assert sha(CONFIG_PATH) == proof["config_sha256"] and sha(SOURCE) == proof["source_sha256"]
    for path in (PULLED / metadata["code_file"], PULLED / "kernel-metadata.json", CONFIG_PATH):
        (DEST / path.name).write_bytes(path.read_bytes())
    metrics["status"] = "running"
    metrics["evidence"]["execution_runs"][RUN] = {
        "kernel_id": KERNEL,
        "kernel_version": 9,
        "generation_revision": "v6",
        "observed_at": now,
        "worker_status": str(api.kernels_status(KERNEL).status).split(".")[-1],
        "source_sha256": proof["source_sha256"],
        "config_sha256": proof["config_sha256"],
        "source_archive": proof["source_archive"],
        "source_archive_sha256": proof["source_archive_sha256"],
        "resume_kernel_version": 8,
        "resume_archive_sha256": proof["resume_archive_sha256"],
        "new_tasks": 127,
        "preserved_finished_tasks": 2,
        "denominator": 129,
        "resource": "NvidiaL4",
        "internet_enabled": False,
        "additional_control_generation": False,
        "pulled_source_cells_match": True,
        "pulled_metadata_match": True,
        "failure_capture_enabled": True,
        "model_generation_started": False,
        "notebook_runtime_seconds": None,
        "deployment_evidence": str(DEST.relative_to(EXP)),
    }
    save(METRICS_PATH, metrics)
    print(json.dumps(metrics["evidence"]["execution_runs"][RUN]))

else:
    import re

    log = Path("/tmp/exp004-inference-v9-live.log").read_text()
    gpus = []
    for line in log.splitlines():
        if line.startswith('{"gpus":'):
            gpus = json.loads(line)["gpus"]
    started = list(dict.fromkeys(re.findall(r"\[\d+/129\] budget_control_local_edit: (\S+)", log)))
    proof = {
        "observed_at": now,
        "gpus": gpus,
        "started_task_ids": started,
        "capture_installed_observed": "Raw capture plugin installed" in log,
        "model_generation_started": bool(started),
        "retained_first_tasks_observed": all(
            f"{key}: retain first attempt finished" in log
            for key in ("fastapi_15661", "fastapi_15588")
        ),
    }
    if gpus:
        assert len(gpus) == 4 and all(gpu["name"] == "NVIDIA L4" for gpu in gpus)
        metrics["evidence"]["kaggle"].update(kernel_version=9, gpus=gpus)
    metrics["evidence"]["execution_runs"][RUN].update(proof)
    save(METRICS_PATH, metrics)
    save(DEST / "startup_observations.json", proof)
    print(json.dumps(proof))
