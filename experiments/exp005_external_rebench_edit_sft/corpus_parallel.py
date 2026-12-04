"""Verify an immutable corpus and partition only its unprocessed tasks."""

from __future__ import annotations

import copy
import json
import shutil
from collections import Counter
from pathlib import Path

from corpus_recovery import checked_corpus_issue, corpus_config_digest
from data_pipeline import digest, file_sha, safe_path, save_json


def parallel_config_digest(config):
    value = copy.deepcopy(config)
    value["external_data"].pop("corpus_parallel", None)
    return corpus_config_digest(value)


def partition_corpus_tasks(tasks, retained_ids, worker_count, reserved_ids=None):
    ids = [task["instance_id"] for task in tasks]
    retained = list(retained_ids)
    if (
        len(ids) != len(set(ids))
        or len(retained) != len(set(retained))
        or not set(retained) <= set(ids)
        or worker_count < 1
    ):
        raise ValueError("corpus_partition_identity_invalid")
    retained_set = set(retained)
    reserved = list(reserved_ids or [])
    if (
        len(reserved) != len(set(reserved))
        or not set(reserved) <= set(ids)
        or retained_set.intersection(reserved)
    ):
        raise ValueError("corpus_reserved_identity_invalid")
    remaining = [issue for issue in ids if issue not in retained_set | set(reserved)]
    if len(remaining) < worker_count:
        raise ValueError("corpus_partition_empty_worker")
    size, extra = divmod(len(remaining), worker_count)
    groups, start = [], 0
    for index in range(worker_count):
        stop = start + size + (index < extra)
        selected = remaining[start:stop]
        groups.append({"index": index, "task_ids": selected, "task_ids_sha256": digest(selected)})
        start = stop
    if [issue for group in groups for issue in group["task_ids"]] != remaining:
        raise ValueError("corpus_partition_coverage_mismatch")
    result = {
        "expected_issues": len(ids),
        "retained_tasks": retained,
        "retained_task_ids_sha256": digest(retained),
        "remaining_issues": len(remaining),
        "task_order_sha256": digest(ids),
        "groups": groups,
    }
    if reserved_ids is not None:
        result.update(
            reserved_tasks=reserved,
            reserved_task_ids_sha256=digest(reserved),
            reserved_issues=len(reserved),
        )
    return result


def locate_corpus_manifest(input_root, expected_sha256):
    paths = [
        path
        for path in Path(input_root).rglob("input_manifest.json")
        if file_sha(path) == expected_sha256
    ]
    if len(paths) != 1:
        raise ValueError("corpus_pinned_manifest_missing_or_ambiguous")
    return paths[0].parent


def preserve_completed_corpus(source, output, plan):
    """Verify both checkpoint generations and all saved files before publishing."""
    source, output = Path(source), Path(output)
    if output.exists() and any(output.iterdir()):
        raise ValueError("corpus_snapshot_destination_not_empty")
    if file_sha(source / "input_manifest.json") != plan["source_manifest_sha256"]:
        raise ValueError("corpus_snapshot_manifest_mismatch")
    manifest = json.loads((source / "input_manifest.json").read_text())
    if (
        manifest["revision"] != plan["revision"]
        or manifest["config_sha256"] != plan["source_config_file_sha256"]
        or digest(manifest["source_manifest"]) != plan["current_contract"]["input"]
        or manifest["processed_issues"] != plan["processed_issues"]
        or manifest["expected_issues"] != plan["expected_issues"]
        or manifest["execution_finished"]
    ):
        raise ValueError("corpus_snapshot_identity_mismatch")
    output.mkdir(parents=True, exist_ok=True)
    copied = 0
    for number, (name, expected) in enumerate(manifest["files"].items(), 1):
        original = safe_path(source, name)
        size = original.stat().st_size
        if (
            copied + size > plan["maximum_bytes"]
            or shutil.disk_usage(output).free < size + plan["reserve_bytes"]
        ):
            raise RuntimeError("corpus_snapshot_capacity_limit")
        if file_sha(original) != expected:
            raise ValueError("corpus_snapshot_source_content_mismatch")
        target = safe_path(output, name)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(original, target)
        if file_sha(target) != expected:
            raise ValueError("corpus_snapshot_copy_content_mismatch")
        copied += size
        if number % plan["progress_every_files"] == 0:
            print(
                json.dumps({"stage": "corpus_snapshot_copy", "files": number, "bytes": copied}),
                flush=True,
            )
    split = json.loads((output / "split_manifest.json").read_text())
    tasks = split["tasks"]
    ids = [task["instance_id"] for task in tasks]
    sealed = {path.parent.name for path in (output / "task_audits").glob("*/issue_checkpoint.json")}
    if (
        len(ids) != len(set(ids))
        or len(ids) != plan["expected_issues"]
        or sealed != set(ids[: plan["processed_issues"]])
    ):
        raise ValueError("corpus_snapshot_sealed_set_mismatch")
    inherited = json.loads((output / "inherited_corpus.json").read_text())
    old_ids = inherited["retained_tasks"]
    if (
        inherited["manifest_sha256"] != plan["inherited_manifest_sha256"]
        or inherited["source_contract"] != plan["inherited_contract"]
        or len(old_ids) != len(set(old_ids))
        or len(old_ids) != plan["inherited_issues"]
        or not set(old_ids) <= sealed
    ):
        raise ValueError("corpus_snapshot_inherited_contract_mismatch")
    examples, audits, eligible = [], [], []
    for task in tasks[: plan["processed_issues"]]:
        contract = (
            plan["inherited_contract"]
            if task["instance_id"] in old_ids
            else plan["current_contract"]
        )
        checkpoint, audit, rows = checked_corpus_issue(output, task, contract)
        prefix = "task_audits/" + task["instance_id"] + "/"
        if any(
            manifest["files"].get(prefix + name) != sha for name, sha in checkpoint["files"].items()
        ):
            raise ValueError("corpus_snapshot_checkpoint_not_in_manifest")
        examples.extend(rows)
        audits.append(audit)
        if audit["environment_verified"]:
            eligible.append(task)
    published_audits = json.loads((output / "environment_audits.json").read_text())
    if Counter(map(digest, audits)) != Counter(map(digest, published_audits)):
        raise ValueError("corpus_snapshot_audit_aggregate_mismatch")
    published_eligible = json.loads((output / "eligible_tasks.json").read_text())
    if Counter(map(digest, eligible)) != Counter(map(digest, published_eligible)):
        raise ValueError("corpus_snapshot_eligible_aggregate_mismatch")
    for name in ("train", "dev"):
        published = [
            json.loads(line) for line in (output / f"{name}.jsonl").read_text().splitlines()
        ]
        expected = [row for row in examples if row["split"] == name]
        if Counter(map(digest, published)) != Counter(map(digest, expected)):
            raise ValueError("corpus_snapshot_teacher_aggregate_mismatch")
    diagnostics = json.loads((output / "diagnostics.json").read_text())
    if (
        len(examples) != plan["teacher_examples"]
        or dict(Counter(row["split"] for row in examples)) != diagnostics["example_counts"]
        or dict(Counter(row["split"] for row in eligible)) != diagnostics["eligible_counts"]
    ):
        raise ValueError("corpus_snapshot_counts_mismatch")
    partition = partition_corpus_tasks(tasks, ids[: plan["processed_issues"]], plan["worker_count"])
    partition.update(
        source_manifest_sha256=plan["source_manifest_sha256"], plan_sha256=digest(plan)
    )
    save_json(output / "partitions.json", partition)
    for name, expected in manifest["files"].items():
        if file_sha(safe_path(output, name)) != expected:
            raise ValueError("corpus_snapshot_final_content_mismatch")
    shutil.copy2(source / "input_manifest.json", output / "input_manifest.json")
    proof = {
        "all_files_verified": True,
        "verified_files": len(manifest["files"]),
        "manifest_sha256": file_sha(output / "input_manifest.json"),
        "partitions_sha256": file_sha(output / "partitions.json"),
        "plan_sha256": digest(plan),
        "processed_issues": len(audits),
        "environment_verified": len(eligible),
        "teacher_examples": len(examples),
        "copied_bytes": copied,
        "remaining_issues": partition["remaining_issues"],
        "worker_task_counts": [len(group["task_ids"]) for group in partition["groups"]],
    }
    save_json(output / "verification.json", proof)
    print(json.dumps({"stage": "corpus_snapshot_verified", **proof}), flush=True)
    return proof


def verified_corpus_partition_config(config):
    """Keep declared conditions separate from paths resolved during setup."""
    snapshot = copy.deepcopy(config)
    entry = snapshot["external_data"]["corpus_parallel"]
    if (
        digest(entry["plan"]) != entry["plan_sha256"]
        or parallel_config_digest(snapshot) != entry["consumer_config_sha256"]
    ):
        raise ValueError("corpus_partition_config_mismatch")
    return snapshot


def select_corpus_partition(config, split, worker_index):
    config = verified_corpus_partition_config(config)
    entry = config["external_data"]["corpus_parallel"]
    plan = entry["plan"]
    root = locate_corpus_manifest(entry["input_root"], plan["source_manifest_sha256"])
    if file_sha(root / "verification.json") != entry["verification_sha256"]:
        raise ValueError("corpus_partition_proof_mismatch")
    proof = json.loads((root / "verification.json").read_text())
    manifest = json.loads((root / "input_manifest.json").read_text())
    partition = json.loads((root / "partitions.json").read_text())
    expected = partition_corpus_tasks(
        split["tasks"],
        partition["retained_tasks"],
        plan["worker_count"],
        plan.get("reserved_tasks"),
    )
    if (
        not proof["all_files_verified"]
        or proof["manifest_sha256"] != plan["source_manifest_sha256"]
        or proof["plan_sha256"] != entry["plan_sha256"]
        or proof["verified_files"] != len(manifest["files"])
        or proof["processed_issues"] != plan["processed_issues"]
        or proof["teacher_examples"] != plan["teacher_examples"]
        or proof["remaining_issues"] != expected["remaining_issues"]
        or proof["worker_task_counts"] != [len(g["task_ids"]) for g in expected["groups"]]
        or proof["partitions_sha256"] != entry["partitions_sha256"]
        or proof["partitions_sha256"] != file_sha(root / "partitions.json")
        or partition
        != {
            **expected,
            "source_manifest_sha256": plan["source_manifest_sha256"],
            "plan_sha256": entry["plan_sha256"],
        }
        or digest(json.loads((root / "split_manifest.json").read_text())) != digest(split)
        or not 0 <= worker_index < plan["worker_count"]
    ):
        raise ValueError("corpus_partition_provenance_mismatch")
    group = partition["groups"][worker_index]
    tasks = {task["instance_id"]: task for task in split["tasks"]}
    selected = [tasks[issue] for issue in group["task_ids"]]
    print(
        json.dumps(
            {
                "stage": "corpus_partition_verified",
                "worker_index": worker_index,
                "assigned_issues": len(selected),
                "task_ids_sha256": group["task_ids_sha256"],
                "base_processed_issues": plan["processed_issues"],
                "base_teacher_examples": plan["teacher_examples"],
                "base_manifest_sha256": plan["source_manifest_sha256"],
            }
        ),
        flush=True,
    )
    return selected, {
        **group,
        "base_manifest_sha256": plan["source_manifest_sha256"],
        "plan_sha256": entry["plan_sha256"],
        "global_expected_issues": plan["expected_issues"],
        "base_processed_issues": plan["processed_issues"],
    }
