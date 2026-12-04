"""Kaggle-only repair of selected immutable tasks, with separately saved evidence."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import tarfile
import time
import traceback
from pathlib import Path

from data_pipeline import file_sha, save_json
from dependency_inputs import place_dependency_input
from prepare_external_dependencies import prepare_one


def repair_digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def repair_tasks(plan):
    path = Path(plan["tasks_path"])
    if file_sha(path) != plan["selected_tasks_sha256"]:
        raise ValueError("Repair task selection changed")
    tasks = json.loads(path.read_text())
    if [t["instance_id"] for t in tasks] != plan["task_ids"]:
        raise ValueError("Repair task identifiers changed")
    return tasks


def find_repair_manifest(input_root, expected_sha):
    matches = [
        p
        for p in Path(input_root).rglob("input_manifest.json")
        if p.is_file() and file_sha(p) == expected_sha
    ]
    if not matches:
        raise ValueError("Pinned repair input manifest is not attached")
    return matches[0]


def checked_repair_file(root, name, expected, verification=None):
    path = (Path(root) / name).resolve()
    if not path.is_relative_to(Path(root).resolve()):
        raise ValueError("Repair input file SHA/path mismatch: " + name)
    actual = verification.sha(path) if verification else file_sha(path)
    if actual != expected:
        raise ValueError("Repair input file SHA/path mismatch: " + name)
    return path


def stage_repair_sources(plan, input_root, output):
    """Copy only selected source archives and their recorded Python interpreter."""
    if repair_digest({k: v for k, v in plan.items() if k != "plan_sha256"}) != plan["plan_sha256"]:
        raise ValueError("Repair plan changed")
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    source_manifest = find_repair_manifest(input_root, plan["source_manifest_sha256"])
    source = json.loads(source_manifest.read_text())
    if source["preparation_source_sha256"] != plan["historical_preparation_source_sha256"]:
        raise ValueError("Historical preparation identity changed")
    archive_name = "source_metadata.tar.gz"
    metadata = checked_repair_file(
        source_manifest.parent, archive_name, source["files"][archive_name]
    )
    # Validate the complete original task file, then match the selected records.
    tasks = repair_tasks(plan)
    selected = {t["instance_id"]: t for t in tasks}
    found, task_hash = {}, hashlib.sha256()
    with tarfile.open(metadata) as archive:
        members = [m for m in archive if m.name == "tasks.jsonl" and m.isfile()]
        if len(members) != 1:
            raise ValueError("Expected one immutable task file")
        for line in archive.extractfile(members[0]):
            task_hash.update(line)
            task = json.loads(line)
            if task["instance_id"] in selected:
                found[task["instance_id"]] = task
    if task_hash.hexdigest() != plan["tasks_file_sha256"] or found != selected:
        raise ValueError("Selected tasks differ from immutable source metadata")
    copied = {}
    snapshots = {task["snapshot_file"]: task["snapshot_sha256"] for task in tasks}
    for name, expected in source["files"].items():
        if name in snapshots:
            if expected != snapshots[name]:
                raise ValueError("Task snapshot differs from preservation manifest")
        elif not name.startswith("interpreters/" + plan["python_version"] + "/"):
            continue
        original = checked_repair_file(source_manifest.parent, name, expected)
        target = output / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(original, target)
        if file_sha(target) != expected:
            raise ValueError("Repair staging copy mismatch")
        copied[name] = expected
    if not snapshots.keys() <= copied.keys():
        raise ValueError("Missing selected source snapshots")
    binary = output / "interpreters" / plan["python_version"] / "bin/python3"
    binary.chmod(binary.stat().st_mode | 0o111)
    for issue in selected:
        name = "dependency_receipts/" + issue + ".json"
        original = checked_repair_file(source_manifest.parent, name, source["files"][name])
        save_json(
            output / "original_receipts" / (issue + ".json"), json.loads(original.read_text())
        )
    save_json(output / "repair_plan.json", plan)
    save_json(
        output / "source_copy_verification.json",
        {
            "source_manifest_sha256": plan["source_manifest_sha256"],
            "tasks_file_sha256": task_hash.hexdigest(),
            "verified_files": len(copied),
            "files": copied,
        },
    )
    print(
        json.dumps(
            {
                "stage": "repair_inputs_verified",
                "tasks": len(selected),
                "verified_files": len(copied),
            }
        ),
        flush=True,
    )


def prepare_repair_task(task, config, output, deadline, *, plan=None):
    """One preparation attempt per selected task; retain failures and version changes."""
    plan = plan if plan is not None else config["external_data"]["environment_repair"]
    if plan.get("dependency_compatibility", {}) != config["external_data"].get(
        "dependency_compatibility", {}
    ):
        raise ValueError("Repair dependency constraints differ from the fixed plan")
    if plan.get("task_test_runtime", {}) != config["external_data"].get("task_test_runtime", {}):
        raise ValueError("Repair test runtime differs from the fixed plan")
    output = Path(output)
    issue = task["instance_id"]
    receipt_path = output / "dependency_receipts" / (issue + ".json")
    if receipt_path.exists():
        raise ValueError("A selected task was already attempted; no implicit retry")
    started = time.monotonic()
    print(json.dumps({"stage": "repair_task_started", "instance_id": issue}), flush=True)
    try:
        receipt = prepare_one(
            task,
            config,
            output,
            output,
            [output],
            output / "unused_python_downloads",
            dict(os.environ),
            deadline,
        )
    except Exception as error:
        receipt = {
            "instance_id": issue,
            "ready": False,
            "offline_install_verified": False,
            "reason": str(error),
            "traceback": traceback.format_exc(),
        }
        if isinstance(error, (subprocess.CalledProcessError, subprocess.TimeoutExpired)):
            receipt.update(
                stdout=error.stdout.decode(errors="replace")
                if isinstance(error.stdout, bytes)
                else error.stdout,
                stderr=error.stderr.decode(errors="replace")
                if isinstance(error.stderr, bytes)
                else error.stderr,
            )
    original = json.loads((output / "original_receipts" / (issue + ".json")).read_text())
    receipt.update(
        elapsed_seconds=time.monotonic() - started,
        repair_plan_sha256=plan["plan_sha256"],
        preparation_source_sha256=config["external_data"][
            "dependency_preparation_next_source_sha256"
        ],
        original_installed=original.get("installed"),
        installed_changed=(
            receipt.get("installed") != original.get("installed") if receipt.get("ready") else None
        ),
    )
    save_json(receipt_path, receipt)
    print(
        json.dumps(
            {
                "stage": "repair_task_result",
                "instance_id": issue,
                "ready": receipt["ready"],
                "reason": receipt.get("reason"),
                "build_requirements": receipt.get("build_requirements"),
                "installed_changed": receipt["installed_changed"],
            }
        ),
        flush=True,
    )
    return receipt


def seal_repair_output(output, plan, receipts):
    output = Path(output)
    files = {
        str(p.relative_to(output)): file_sha(p)
        for p in sorted(output.rglob("*"))
        if p.is_file() and p.name not in {"input_manifest.json", "verification.json"}
    }
    manifest = {
        "plan_sha256": plan["plan_sha256"],
        "preparation_source_sha256": plan["next_preparation_source_sha256"],
        "source_manifest_sha256": plan["source_manifest_sha256"],
        "tasks": plan["task_ids"],
        "ready_tasks": [r["instance_id"] for r in receipts if r["ready"]],
        "failed_tasks": [r["instance_id"] for r in receipts if not r["ready"]],
        "files": files,
    }
    save_json(output / "input_manifest.json", manifest)
    for name, expected in files.items():
        checked_repair_file(output, name, expected)
    proof = {
        "manifest_sha256": file_sha(output / "input_manifest.json"),
        "all_files_verified": True,
        "verified_files": len(files),
    }
    save_json(output / "verification.json", proof)
    print(
        json.dumps(
            {
                "stage": "repair_preparation_saved",
                **proof,
                "ready_tasks": manifest["ready_tasks"],
                "failed_tasks": manifest["failed_tasks"],
            }
        ),
        flush=True,
    )
    return manifest


def verify_repair_input(input_root, expected_sha, plan, verification=None):
    path = (
        verification.manifest_root(None, expected_sha) / "input_manifest.json"
        if verification
        else find_repair_manifest(input_root, expected_sha)
    )
    manifest = json.loads(path.read_text())
    if (
        manifest["plan_sha256"] != plan["plan_sha256"]
        or manifest["preparation_source_sha256"] != plan["next_preparation_source_sha256"]
    ):
        raise ValueError("Repair input implementation changed")
    proof = json.loads((path.parent / "verification.json").read_text())
    if (
        proof["manifest_sha256"] != expected_sha
        or not proof["all_files_verified"]
        or proof["verified_files"] != len(manifest["files"])
    ):
        raise ValueError("Repair preservation verification mismatch")
    for name, expected in manifest["files"].items():
        checked_repair_file(path.parent, name, expected, verification)
    return path.parent, manifest


def attach_verified_repair_inputs(config, verification=None):
    """Append verified repairs after old receipts without replacing immutable inputs."""
    settings = config["external_data"]
    roots, selected = [], set()
    for entry in settings.get("verified_environment_repairs", []):
        if verification:
            verification.note(
                "repair_input_start", force=True, manifest_sha256=entry["manifest_sha256"]
            )
        plan = settings[entry["plan_key"]]
        if (
            repair_digest({k: v for k, v in plan.items() if k != "plan_sha256"})
            != plan["plan_sha256"]
        ):
            raise ValueError("Repair plan changed before teacher generation")
        tasks = entry["task_ids"]
        if not tasks or len(set(tasks)) != len(tasks) or selected.intersection(tasks):
            raise ValueError("Duplicate or empty repair task selection")
        root, manifest = verify_repair_input(
            settings["dependency_metadata_transport"]["input_root"],
            entry["manifest_sha256"],
            plan,
            verification,
        )
        if (
            manifest["source_manifest_sha256"] != plan["source_manifest_sha256"]
            or manifest["tasks"] != plan["task_ids"]
            or not set(tasks) <= set(manifest["ready_tasks"])
        ):
            raise ValueError("Repair source or ready tasks mismatch")
        receipt_names = {"dependency_receipts/" + issue + ".json" for issue in tasks}
        if not receipt_names <= manifest["files"].keys():
            raise ValueError("Repair task receipt missing from manifest")
        inventory_files = set()
        for issue in tasks:
            receipt = json.loads((root / "dependency_receipts" / (issue + ".json")).read_text())
            if (
                receipt["instance_id"] != issue
                or not receipt["ready"]
                or not receipt.get("offline_install_verified")
                or receipt["repair_plan_sha256"] != plan["plan_sha256"]
                or receipt["preparation_source_sha256"] != plan["next_preparation_source_sha256"]
                or any(manifest["files"].get(name) != sha for name, sha in receipt["files"].items())
            ):
                raise ValueError("Repair receipt identity or file contract mismatch")
            inventory = receipt.get("test_runtime", {}).get("inventory", {})
            for key in ("raw_file", "json_file"):
                if key in inventory:
                    name = inventory[key]
                    if name not in receipt["files"]:
                        raise ValueError("Repair inventory missing from receipt")
                    checked_repair_file(root, name, receipt["files"][name], verification)
                    inventory_files.add(name)
        view = Path(settings["dependency_source_cache_dir"]) / (
            "verified_repairs/" + entry["manifest_sha256"]
        )
        if view.exists():
            raise ValueError("Repair input view must be fresh")
        view.mkdir(parents=True)
        for placed, name in enumerate(manifest["files"], 1):
            # Expose receipts only for tasks explicitly selected from this version.
            if name.startswith("dependency_receipts/") and name not in receipt_names:
                continue
            if name in inventory_files:
                # Runtime checks deliberately require real files inside this view.
                target = (view / name).resolve()
                if not target.is_relative_to(view.resolve()):
                    raise ValueError("Repair inventory destination escapes")
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(root / name, target)
                checked_repair_file(view, name, manifest["files"][name], verification)
            else:
                place_dependency_input(root / name, view / name, name)
            if verification:
                verification.note(
                    "repair_view_progress",
                    placed_files=placed,
                    total_files=len(manifest["files"]),
                    file=name,
                )
        save_json(
            view / "repair_input_reference.json",
            {"manifest_sha256": entry["manifest_sha256"], "selected_tasks": tasks},
        )
        roots.append(str(view))
        selected.update(tasks)
        print(
            json.dumps(
                {
                    "stage": "teacher_repair_input_verified",
                    "manifest_sha256": entry["manifest_sha256"],
                    "verified_files": len(manifest["files"]),
                    "selected_tasks": tasks,
                }
            ),
            flush=True,
        )
    settings["dependency_dirs"] = [*settings.get("dependency_dirs", []), *roots]
    return roots
