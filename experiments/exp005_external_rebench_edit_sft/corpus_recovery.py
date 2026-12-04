"""Verify and preserve sealed teacher results without rewriting their old contracts."""

from __future__ import annotations

import copy
import json
import shutil
from pathlib import Path

from data_pipeline import digest, file_sha, resume_issue, safe_path, save_json


def corpus_config_digest(config):
    value = copy.deepcopy(config)
    value["runtime"].pop("kaggle", None)
    value["experiment"].pop("notebooks", None)
    value["external_data"].pop("corpus_recovery", None)
    value["external_data"].pop("dependency_preparation_next_source_sha256", None)
    return digest(value)


def checked_corpus_issue(root, task, expected_contract):
    directory = safe_path(root, "task_audits/" + task["instance_id"])
    checkpoint = json.loads((directory / "issue_checkpoint.json").read_text())
    contract = {"task": digest(task), **expected_contract}
    if checkpoint["contract"] != contract:
        raise ValueError("recovery_issue_contract_mismatch")
    if not {"audit.json", "examples.json"} <= checkpoint["files"].keys():
        raise ValueError("recovery_required_files_missing")
    if any(
        "workspace" in Path(n).parts or n == "issue_checkpoint.json" for n in checkpoint["files"]
    ):
        raise ValueError("recovery_unexpected_checkpoint_file")
    audit, examples = resume_issue(directory, contract)
    if audit["instance_id"] != task["instance_id"] or audit["split"] != task["split"]:
        raise ValueError("recovery_audit_identity_mismatch")
    if any(
        row["instance_id"] != task["instance_id"] or row["split"] != task["split"]
        for row in examples
    ):
        raise ValueError("recovery_example_identity_mismatch")
    if examples and (
        not audit.get("teacher_tests", {}).get("resolved") or task["split"] == "confirm"
    ):
        raise ValueError("recovery_examples_without_passing_tests")
    return checkpoint, audit, examples


def preserve_corpus(source, output, plan):
    source, output = Path(source), Path(output)
    if output.exists() and any(output.iterdir()):
        raise ValueError("recovery_destination_not_empty")
    split_path = source / "split_manifest.json"
    split = json.loads(split_path.read_text())
    tasks = split["tasks"]
    observed = plan["observed_results"]
    ids = [r["instance_id"] for r in observed]
    if (
        len(tasks) != plan["expected_issues"]
        or len({t["instance_id"] for t in tasks}) != len(tasks)
        or len(set(ids)) != len(ids)
        or ids != [t["instance_id"] for t in tasks[: len(ids)]]
    ):
        raise ValueError("recovery_task_order_mismatch")
    checkpoints = {p.parent.name for p in (source / "task_audits").glob("*/issue_checkpoint.json")}
    if checkpoints != set(ids):
        raise ValueError("recovery_sealed_task_set_mismatch")
    if not plan["rerun_reasons"].keys() <= checkpoints:
        raise ValueError("recovery_rerun_not_sealed")
    output.mkdir(parents=True, exist_ok=True)
    shutil.copy2(split_path, output / "split_manifest.json")
    files, retained, archived = {}, [], []
    totals = {
        "verified_issues": 0,
        "environment_verified": 0,
        "teacher_examples": 0,
        "copied_bytes": 0,
    }
    for task, row in zip(tasks, observed, strict=False):
        issue = task["instance_id"]
        directory = safe_path(source, "task_audits/" + issue)
        checkpoint, audit, examples = checked_corpus_issue(source, task, plan["contract"])
        if (
            audit["environment_verified"] != row["environment_verified"]
            or len(examples) != row["teacher_examples"]
            or audit.get("reason") != row["reason"]
            or audit.get("teacher_error") != row["teacher_error"]
            or audit.get("teacher", {}).get("reason") != row["teacher_rejection"]
        ):
            raise ValueError("recovery_log_audit_mismatch")
        rerun = issue in plan["rerun_reasons"]
        if rerun and (examples or audit.get("reason") != plan["rerun_reasons"][issue]):
            raise ValueError("recovery_rerun_reason_mismatch")
        prefix = ("history/" if rerun else "task_audits/") + issue
        declared = {
            **checkpoint["files"],
            "issue_checkpoint.json": file_sha(directory / "issue_checkpoint.json"),
        }
        for name, expected in declared.items():
            original = safe_path(directory, name)
            size = original.stat().st_size
            if (
                totals["copied_bytes"] + size > plan["maximum_bytes"]
                or shutil.disk_usage(output).free < size + plan["reserve_bytes"]
            ):
                raise RuntimeError("recovery_capacity_limit")
            if file_sha(original) != expected:
                raise ValueError("recovery_file_changed_during_copy")
            relative = prefix + "/" + name
            target = safe_path(output, relative)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(original, target)
            if file_sha(target) != expected:
                raise ValueError("recovery_copy_sha_mismatch")
            files[relative] = expected
            totals["copied_bytes"] += size
        (archived if rerun else retained).append(issue)
        totals["verified_issues"] += 1
        totals["environment_verified"] += int(audit["environment_verified"])
        totals["teacher_examples"] += len(examples)
        if totals["verified_issues"] % 25 == 0:
            print(json.dumps({"stage": "corpus_recovery_progress", **totals}), flush=True)
    files["split_manifest.json"] = file_sha(output / "split_manifest.json")
    manifest = {
        "revision": plan["revision"],
        "plan_sha256": digest(plan),
        "source_kernel": plan["source_kernel"],
        "source_version": plan["source_version"],
        "source_contract": plan["contract"],
        "retained_tasks": retained,
        "archived_tasks": archived,
        "files": files,
        **totals,
    }
    # Re-read all destination files before publishing a success receipt.
    for name, expected in files.items():
        if file_sha(safe_path(output, name)) != expected:
            raise ValueError("recovery_final_sha_mismatch")
    save_json(output / "input_manifest.json", manifest)
    proof = {
        "manifest_sha256": file_sha(output / "input_manifest.json"),
        "plan_sha256": digest(plan),
        "all_files_verified": True,
        "verified_files": len(files),
        "retained_issues": len(retained),
        "archived_issues": len(archived),
        **totals,
    }
    save_json(output / "verification.json", proof)
    print(json.dumps({"stage": "corpus_recovery_verified", **proof}), flush=True)
    return proof


def attach_corpus_recovery(config, output, split, input_manifest, package, consumer_config_digest):
    entry = config["external_data"].get("corpus_recovery")
    if not entry:
        return {}
    if (
        entry["consumer_config_sha256"] != consumer_config_digest
        or file_sha(Path(package) / "exp005_external_rebench_edit_sft_data.py")
        != entry["consumer_source_sha256"]
    ):
        raise ValueError("recovery_consumer_contract_mismatch")
    paths = [
        p
        for p in Path(entry["input_root"]).rglob("input_manifest.json")
        if file_sha(p) == entry["manifest_sha256"]
    ]
    if len(paths) != 1:
        raise ValueError("recovery_pinned_manifest_missing_or_ambiguous")
    root = paths[0].parent
    manifest = json.loads(paths[0].read_text())
    proof = json.loads((root / "verification.json").read_text())
    if (
        manifest["plan_sha256"] != entry["plan_sha256"]
        or manifest["source_contract"] != entry["source_contract"]
        or proof["manifest_sha256"] != entry["manifest_sha256"]
        or not proof["all_files_verified"]
        or proof["verified_files"] != len(manifest["files"])
        or manifest["revision"] != config["external_data"]["revision"]
        or digest(input_manifest) != manifest["source_contract"]["input"]
    ):
        raise ValueError("recovery_input_contract_mismatch")
    for name, expected in manifest["files"].items():
        if file_sha(safe_path(root, name)) != expected:
            raise ValueError("recovery_input_content_mismatch")
    if digest(json.loads((root / "split_manifest.json").read_text())) != digest(split):
        raise ValueError("recovery_split_mismatch")
    tasks = {t["instance_id"]: t for t in split["tasks"]}
    ids = manifest["retained_tasks"]
    if len(ids) != len(set(ids)) or set(ids) & set(manifest["archived_tasks"]):
        raise ValueError("recovery_retained_task_set_invalid")
    result = {}
    for issue in ids:
        checkpoint, _, _ = checked_corpus_issue(root, tasks[issue], manifest["source_contract"])
        prefix = "task_audits/" + issue + "/"
        names = [prefix + n for n in checkpoint["files"]] + [prefix + "issue_checkpoint.json"]
        if any(n not in manifest["files"] for n in names):
            raise ValueError("recovery_checkpoint_not_in_manifest")
        for name in names:
            target = safe_path(output, name)
            if target.exists():
                raise ValueError("recovery_destination_not_empty")
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(safe_path(root, name), target)
            if file_sha(target) != manifest["files"][name]:
                raise ValueError("recovery_restore_sha_mismatch")
        result[issue] = checkpoint["contract"]
    save_json(
        Path(output) / "inherited_corpus.json",
        {
            "manifest_sha256": entry["manifest_sha256"],
            "plan_sha256": entry["plan_sha256"],
            "retained_tasks": ids,
            "archived_tasks": manifest["archived_tasks"],
            "source_contract": manifest["source_contract"],
        },
    )
    print(
        json.dumps(
            {
                "stage": "corpus_recovery_attached",
                "retained_issues": len(result),
                "teacher_examples": manifest["teacher_examples"],
                "manifest_sha256": entry["manifest_sha256"],
            }
        ),
        flush=True,
    )
    return result
