"""Continue disjoint tasks from pinned verification receipts, keeping source jobs intact."""

import json
from pathlib import Path

from corpus_parallel import partition_corpus_tasks, verified_corpus_partition_config
from data_pipeline import digest, file_sha


def select_corpus_partition(config, split, worker_index):
    config = verified_corpus_partition_config(config)
    entry = config["external_data"]["corpus_parallel"]
    plan = entry["plan"]
    owner, slug = plan["verification_kernel"].split("/")
    root = Path(entry["input_root"])
    paths = [
        root / slug / "artifacts/output_verification/verification.json",
        root / "notebooks" / owner / slug / "artifacts/output_verification/verification.json",
    ]
    matching = [p for p in paths if p.is_file() and file_sha(p) == entry["verification_sha256"]]
    if len(matching) != 1:
        raise ValueError("verified_partition_receipt_missing_or_ambiguous")
    proof = json.loads(matching[0].read_text())
    base = plan["base_retained_tasks"]
    receipts = proof["source_receipts"]
    retained = base + [issue for receipt in receipts for issue in receipt["task_ids"]]
    expected = partition_corpus_tasks(
        split["tasks"], retained, plan["worker_count"], plan["reserved_tasks"]
    )
    identities = [
        {
            k: r[k]
            for k in (
                "kernel",
                "version",
                "manifest_sha256",
                "processed_issues",
                "teacher_examples",
            )
        }
        for r in receipts
    ]
    if (
        not proof["all_files_verified"]
        or not all(r["all_files_verified"] and r["manifest_itself_verified"] for r in receipts)
        or any(len(r["task_ids"]) != r["processed_issues"] for r in receipts)
        or proof["plan_sha256"] != plan["verification_plan_sha256"]
        or identities != plan["verified_sources"]
        or digest(base) != plan["base_retained_task_ids_sha256"]
        or len(base) != proof["retained_processed_issues"]
        or len(retained) != proof["published_processed_issues"]
        or len(retained) != plan["processed_issues"]
        or proof["published_teacher_examples"] != plan["teacher_examples"]
        or expected["expected_issues"] != plan["expected_issues"]
        or expected["task_order_sha256"] != plan["task_order_sha256"]
        or digest(expected) != entry["partitions_sha256"]
        or not 0 <= worker_index < plan["worker_count"]
    ):
        raise ValueError("verified_partition_provenance_mismatch")
    group = expected["groups"][worker_index]
    tasks = {task["instance_id"]: task for task in split["tasks"]}
    selected = [tasks[issue] for issue in group["task_ids"]]
    provenance = {
        **group,
        "plan_sha256": entry["plan_sha256"],
        "verification_sha256": entry["verification_sha256"],
        "verified_sources": identities,
        "base_preservation": plan["base_preservation"],
        "global_expected_issues": plan["expected_issues"],
        "base_processed_issues": plan["processed_issues"],
        "reserved_issues": len(plan["reserved_tasks"]),
    }
    print(
        json.dumps(
            {
                "stage": "corpus_partition_verified",
                "worker_index": worker_index,
                "assigned_issues": len(selected),
                "task_ids_sha256": group["task_ids_sha256"],
                "base_processed_issues": plan["processed_issues"],
                "reserved_issues": len(plan["reserved_tasks"]),
                "verification_sha256": entry["verification_sha256"],
            }
        ),
        flush=True,
    )
    return selected, provenance
