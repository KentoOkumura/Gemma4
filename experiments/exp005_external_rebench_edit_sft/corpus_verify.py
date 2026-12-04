"""Verify published generations without rerunning tasks or changing partitions."""

import json
from pathlib import Path

from corpus_merge import checked_generation
from data_pipeline import digest, file_sha


def verify_generations(sources, plan):
    if len(sources) != len(plan["sources"]):
        raise ValueError("verification_source_count_mismatch")
    seen = set(plan["retained_tasks"])
    receipts = []
    for source, spec in zip(sources, plan["sources"], strict=True):
        source = Path(source)
        split_path = source / "split_manifest.json"
        if file_sha(split_path) != plan["split_file_sha256"]:
            raise ValueError("verification_split_mismatch")
        manifest, audits, examples, _, _ = checked_generation(
            source, spec, json.loads(split_path.read_text())
        )
        actual = {str(p.relative_to(source)) for p in source.rglob("*") if p.is_file()}
        if actual != set(manifest["files"]) | {"input_manifest.json"}:
            raise ValueError("verification_unlisted_or_missing_file")
        if seen.intersection(spec["task_ids"]):
            raise ValueError("verification_task_overlap")
        seen.update(spec["task_ids"])
        receipt = {
            "source": spec["name"],
            "kernel": spec["kernel"],
            "version": spec["version"],
            "manifest_sha256": spec["manifest_sha256"],
            "verified_files": len(manifest["files"]),
            "manifest_itself_verified": True,
            "all_files_verified": True,
            "task_ids": spec["task_ids"],
            "processed_issues": len(audits),
            "teacher_examples": len(examples),
        }
        receipts.append(receipt)
        print(json.dumps({"stage": "generation_fully_verified", **receipt}), flush=True)
    if not seen <= set(plan["all_task_ids"]):
        raise ValueError("verification_unknown_task")
    return {
        "plan_sha256": digest(plan),
        "all_files_verified": True,
        "source_receipts": receipts,
        "verified_files": sum(r["verified_files"] for r in receipts),
        "new_processed_issues": sum(r["processed_issues"] for r in receipts),
        "new_teacher_examples": sum(r["teacher_examples"] for r in receipts),
        "retained_processed_issues": len(plan["retained_tasks"]),
        "published_processed_issues": len(seen),
        "published_teacher_examples": plan["retained_teacher_examples"]
        + sum(r["teacher_examples"] for r in receipts),
        "remaining_issues": len(plan["all_task_ids"]) - len(seen),
        "unsaved_counts_excluded": True,
        "teacher_generation_started": False,
    }
