"""Verify all published generations and merge disjoint sealed teacher results."""

from __future__ import annotations

import json
import shutil
from collections import Counter
from pathlib import Path

from corpus_parallel import partition_corpus_tasks
from corpus_recovery import checked_corpus_issue
from data_pipeline import digest, file_sha, safe_path, save_json


def checked_generation(source, spec, split):
    """Validate every declared file, task contract and aggregate before copying."""
    source = Path(source)
    if file_sha(source / "input_manifest.json") != spec["manifest_sha256"]:
        raise ValueError("merge_manifest_mismatch")
    manifest = json.loads((source / "input_manifest.json").read_text())
    if (
        manifest["config_sha256"] != spec["config_sha256"]
        or manifest["revision"] != spec["revision"]
        or digest(manifest["source_manifest"]) != spec["input_sha256"]
        or manifest["processed_issues"] != len(spec["task_ids"])
        or manifest["expected_issues"] != spec["expected_issues"]
        or manifest["execution_finished"] is not spec.get("execution_finished", False)
        or (
            manifest["execution_finished"]
            and manifest["processed_issues"] != manifest["expected_issues"]
        )
        or digest(json.loads((source / "split_manifest.json").read_text())) != digest(split)
    ):
        raise ValueError("merge_generation_identity_mismatch")
    for number, (name, expected) in enumerate(manifest["files"].items(), 1):
        if file_sha(safe_path(source, name)) != expected:
            raise ValueError("merge_source_file_mismatch")
        if number % 250 == 0:
            print(
                json.dumps(
                    {"stage": "merge_verify_files", "source": spec["name"], "files": number}
                ),
                flush=True,
            )
    tasks = {task["instance_id"]: task for task in split["tasks"]}
    if len(tasks) != len(split["tasks"]) or len(spec["task_ids"]) != len(set(spec["task_ids"])):
        raise ValueError("merge_duplicate_task")
    sealed = {
        Path(name).parts[1]
        for name in manifest["files"]
        if name.startswith("task_audits/") and name.endswith("/issue_checkpoint.json")
    }
    if sealed != set(spec["task_ids"]) or not sealed <= tasks.keys():
        raise ValueError("merge_sealed_set_mismatch")
    if spec.get("partition") is not None:
        if (
            manifest["partition"] != spec["partition"]
            or json.loads((source / "partition_manifest.json").read_text()) != spec["partition"]
        ):
            raise ValueError("merge_partition_mismatch")
        if spec["task_ids"] != spec["partition"]["task_ids"][: len(sealed)]:
            raise ValueError("merge_partition_prefix_mismatch")
    audits, examples, eligible, contracts = [], [], [], {}
    for issue in spec["task_ids"]:
        contract = spec["contract_overrides"].get(issue, spec["contract"])
        checkpoint, audit, rows = checked_corpus_issue(source, tasks[issue], contract)
        if any(
            manifest["files"].get(f"task_audits/{issue}/{name}") != sha
            for name, sha in checkpoint["files"].items()
        ):
            raise ValueError("merge_unlisted_checkpoint_file")
        contracts[issue] = contract
        audits.append(audit)
        examples.extend(rows)
        if audit["environment_verified"]:
            eligible.append(tasks[issue])
    for name, rows in (("environment_audits.json", audits), ("eligible_tasks.json", eligible)):
        if Counter(map(digest, json.loads((source / name).read_text()))) != Counter(
            map(digest, rows)
        ):
            raise ValueError("merge_audit_aggregate_mismatch")
    for name in ("train", "dev"):
        rows = [json.loads(line) for line in (source / f"{name}.jsonl").read_text().splitlines()]
        if Counter(map(digest, rows)) != Counter(
            map(digest, (row for row in examples if row["split"] == name))
        ):
            raise ValueError("merge_teacher_aggregate_mismatch")
    diagnostics = json.loads((source / "diagnostics.json").read_text())
    if (
        len(examples) != spec["teacher_examples"]
        or dict(Counter(row["split"] for row in examples)) != diagnostics["example_counts"]
        or dict(Counter(row["split"] for row in eligible)) != diagnostics["eligible_counts"]
    ):
        raise ValueError("merge_counts_mismatch")
    return manifest, audits, examples, eligible, contracts


def merge_corpora(sources, output, plan):
    """Copy each source byte once, retaining originals of rewritten aggregates."""
    output = Path(output)
    if output.exists() and any(output.iterdir()):
        raise ValueError("merge_destination_not_empty")
    output.mkdir(parents=True, exist_ok=True)
    specs = plan["sources"]
    if len(sources) != len(specs) or len({s["name"] for s in specs}) != len(specs):
        raise ValueError("merge_source_set_mismatch")
    split = json.loads((Path(sources[0]) / "split_manifest.json").read_text())
    if (
        file_sha(Path(sources[0]) / "split_manifest.json") != plan["split_file_sha256"]
        or len(split["tasks"]) != plan["expected_issues"]
    ):
        raise ValueError("merge_split_mismatch")
    examples, audits, eligible, contracts, receipts = [], [], [], {}, []
    copied, checked_files = 0, {}
    for source, spec in zip(map(Path, sources), specs, strict=True):
        manifest, source_audits, rows, source_eligible, source_contracts = checked_generation(
            source, spec, split
        )
        if contracts.keys() & source_contracts.keys():
            raise ValueError("merge_overlapping_tasks")
        if spec["input_sha256"] != plan["input_sha256"] or spec["revision"] != plan["revision"]:
            raise ValueError("merge_source_input_mismatch")
        for name, sha in {
            **manifest["files"],
            "input_manifest.json": spec["manifest_sha256"],
        }.items():
            sealed_file = (
                name.startswith("task_audits/") and Path(name).parts[1] in source_contracts
            )
            target_name = name if sealed_file else f"source_metadata/{spec['name']}/{name}"
            if target_name in checked_files:
                raise ValueError("merge_copy_collision")
            original, target = safe_path(source, name), safe_path(output, target_name)
            size = original.stat().st_size
            if (
                copied + size > plan["maximum_bytes"]
                or shutil.disk_usage(output).free < size + plan["reserve_bytes"]
            ):
                raise RuntimeError("merge_capacity_limit")
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(original, target)
            if file_sha(target) != sha:
                raise ValueError("merge_copy_mismatch")
            checked_files[target_name] = sha
            copied += size
            if len(checked_files) % plan["progress_every_files"] == 0:
                print(
                    json.dumps(
                        {"stage": "merge_copy", "files": len(checked_files), "bytes": copied}
                    ),
                    flush=True,
                )
        audits.extend(source_audits)
        examples.extend(rows)
        eligible.extend(source_eligible)
        contracts.update(source_contracts)
        receipts.append(
            {
                "name": spec["name"],
                "kernel": spec["kernel"],
                "version": spec["version"],
                "manifest_sha256": spec["manifest_sha256"],
                "verified_files": len(manifest["files"]),
                "processed_issues": len(source_audits),
                "teacher_examples": len(rows),
            }
        )
    if len(contracts) != plan["processed_issues"] or len(examples) != plan["teacher_examples"]:
        raise ValueError("merge_total_mismatch")
    order = {task["instance_id"]: index for index, task in enumerate(split["tasks"])}
    retained = sorted(contracts, key=order.__getitem__)
    audits.sort(key=lambda row: order[row["instance_id"]])
    eligible.sort(key=lambda row: order[row["instance_id"]])
    examples.sort(key=lambda row: order[row["instance_id"]])
    save_json(output / "split_manifest.json", split)
    save_json(output / "environment_audits.json", audits)
    save_json(output / "eligible_tasks.json", eligible)
    save_json(output / "retained_contracts.json", contracts)
    save_json(output / "source_verification.json", receipts)
    save_json(
        output / "diagnostics.json",
        {
            "example_counts": dict(Counter(r["split"] for r in examples)),
            "eligible_counts": dict(Counter(r["split"] for r in eligible)),
        },
    )
    for name in ("train", "dev"):
        (output / f"{name}.jsonl").write_text(
            "".join(
                json.dumps(row, ensure_ascii=False) + "\n"
                for row in examples
                if row["split"] == name
            )
        )
    for name, sha in checked_files.items():
        if file_sha(safe_path(output, name)) != sha:
            raise ValueError("merge_final_copy_mismatch")
    files = {
        f.relative_to(output).as_posix(): file_sha(f) for f in output.rglob("*") if f.is_file()
    }
    base_manifest = json.loads((Path(sources[0]) / "input_manifest.json").read_text())
    save_json(
        output / "input_manifest.json",
        {
            "revision": plan["revision"],
            "config_sha256": digest(plan),
            "source_manifest": base_manifest["source_manifest"],
            "files": files,
            "processed_issues": len(audits),
            "expected_issues": plan["expected_issues"],
            "global_expected_issues": plan["expected_issues"],
            "execution_finished": False,
            "merge_plan_sha256": digest(plan),
        },
    )
    manifest_sha = file_sha(output / "input_manifest.json")
    consumer_plan = {
        "source_manifest_sha256": manifest_sha,
        "processed_issues": len(audits),
        "expected_issues": plan["expected_issues"],
        "teacher_examples": len(examples),
        "worker_count": plan["worker_count"],
        "merge_plan_sha256": digest(plan),
    }
    if "reserved_tasks" in plan:
        consumer_plan["reserved_tasks"] = plan["reserved_tasks"]
    partitions = partition_corpus_tasks(
        split["tasks"], retained, plan["worker_count"], plan.get("reserved_tasks")
    )
    partitions.update(source_manifest_sha256=manifest_sha, plan_sha256=digest(consumer_plan))
    save_json(output / "partitions.json", partitions)
    for name, sha in files.items():
        if file_sha(safe_path(output, name)) != sha:
            raise ValueError("merge_final_manifest_mismatch")
    proof = {
        "all_files_verified": True,
        "verified_files": len(files),
        "source_receipts": receipts,
        "manifest_sha256": manifest_sha,
        "partitions_sha256": file_sha(output / "partitions.json"),
        "plan_sha256": digest(consumer_plan),
        "consumer_plan": consumer_plan,
        "merge_plan_sha256": digest(plan),
        "processed_issues": len(audits),
        "environment_verified": len(eligible),
        "teacher_examples": len(examples),
        "remaining_issues": partitions["remaining_issues"],
        "copied_bytes": copied,
        "worker_task_counts": [len(g["task_ids"]) for g in partitions["groups"]],
    }
    if "reserved_tasks" in plan:
        proof["reserved_issues"] = partitions["reserved_issues"]
    save_json(output / "verification.json", proof)
    print(json.dumps({"stage": "merged_corpus_verified", **proof}), flush=True)
    return proof
