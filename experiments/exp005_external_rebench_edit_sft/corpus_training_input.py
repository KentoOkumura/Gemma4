"""Assemble immutable teacher rows into a complete, verified training input."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from corpus_merge import checked_generation
from data_pipeline import digest, file_sha, save_json
from training import validate_rows, verify_input_manifest


def locate_training_sources(input_root, specs):
    """Check only known Notebook mount paths, never recursively scan task logs."""
    roots = []
    for spec in specs:
        owner, slug = spec["kernel"].split("/")
        candidates = [
            Path(input_root) / slug / spec["output_path"],
            Path(input_root) / "notebooks" / owner / slug / spec["output_path"],
        ]
        found = {
            p.resolve()
            for p in candidates
            if (p / "input_manifest.json").is_file()
            and file_sha(p / "input_manifest.json") == spec["manifest_sha256"]
        }
        if len(found) != 1:
            raise ValueError("training_source_missing_or_ambiguous:" + spec["name"])
        roots.append(found.pop())
    return roots


def validate_training_examples(examples, tasks, max_tokens):
    """Preserve rows; reject duplicates, split leakage and invalid token columns."""
    identities, token_rows = set(), set()
    for row in examples:
        task = tasks.get(row["instance_id"])
        if task is None or row["split"] != task["split"] or row["repo"] != task["repo"]:
            raise ValueError("training_example_task_mismatch")
        if row["split"] not in {"train", "dev"}:
            raise ValueError("training_confirmation_leak")
        identity = (row["instance_id"], row["edit_index"])
        if identity in identities:
            raise ValueError("training_duplicate_edit")
        identities.add(identity)
        token_hash = digest({k: row[k] for k in ("input_ids", "labels", "attention_mask")})
        if token_hash in token_rows:
            raise ValueError("training_duplicate_token_row")
        token_rows.add(token_hash)
        if type(row["edit_index"]) is not int or row["edit_index"] < 0:
            raise ValueError("training_invalid_edit_index")
        if any(type(t) is not int or t < 0 for t in row["input_ids"]):
            raise ValueError("training_invalid_token_id")
        if any(type(t) is not int for t in row["labels"]):
            raise ValueError("training_invalid_label_type")
        if any(type(m) is not int or m != 1 for m in row["attention_mask"]):
            raise ValueError("training_invalid_unpadded_mask")
        if row["supervised_tokens"] != sum(label != -100 for label in row["labels"]):
            raise ValueError("training_supervised_count_mismatch")
        validate_rows([row], max_tokens)
    train = [r for r in examples if r["split"] == "train"]
    validate_rows(train, max_tokens)
    dev = [r for r in examples if r["split"] == "dev"]
    if dev:
        validate_rows(dev, max_tokens)
    groups = {}
    for task in tasks.values():
        for repo in task.get("group_repos", [task["repo"]]):
            previous = groups.setdefault(repo.lower(), task["split"])
            if previous != task["split"]:
                raise ValueError("training_repository_split_overlap")
    return {
        "example_counts": dict(Counter(r["split"] for r in examples)),
        "example_task_counts": dict(Counter(tasks[i]["split"] for i in {x[0] for x in identities})),
        "maximum_tokens": max(len(r["input_ids"]) for r in examples),
        "supervised_tokens": sum(r["supervised_tokens"] for r in examples),
        "duplicate_edits": 0,
        "duplicate_token_rows": 0,
        "confirmation_examples": 0,
        "repository_split_overlap": False,
    }


def assemble_training_corpus(sources, output, plan):
    """Verify every source file, retain provenance, write exact teacher rows once."""
    output = Path(output)
    if output.exists() and any(output.iterdir()):
        raise ValueError("training_destination_not_empty")
    if len(sources) != len(plan["sources"]) or len({s["name"] for s in plan["sources"]}) != len(
        sources
    ):
        raise ValueError("training_source_set_mismatch")
    split = json.loads((Path(sources[0]) / "split_manifest.json").read_text())
    tasks = {t["instance_id"]: t for t in split["tasks"]}
    if len(tasks) != len(split["tasks"]) or list(tasks) != plan["all_task_ids"]:
        raise ValueError("training_task_order_mismatch")
    examples, audits, eligible, receipts, provenance = [], [], [], [], {}
    manifests = []
    for source, spec in zip(map(Path, sources), plan["sources"], strict=True):
        print(
            json.dumps({"stage": "training_source_verify_start", "source": spec["name"]}),
            flush=True,
        )
        if file_sha(source / "split_manifest.json") != plan["split_file_sha256"]:
            raise ValueError("training_split_sha_mismatch")
        manifest, source_audits, rows, source_eligible, contracts = checked_generation(
            source, spec, split
        )
        if spec["revision"] != plan["revision"] or provenance.keys() & contracts.keys():
            raise ValueError("training_source_identity_or_overlap")
        for issue in contracts:
            name = f"task_audits/{issue}/issue_checkpoint.json"
            provenance[issue] = {
                "source": spec["name"],
                "checkpoint_sha256": manifest["files"][name],
                "contract": contracts[issue],
            }
        manifests.append((spec, source / "input_manifest.json"))
        audits.extend(source_audits)
        examples.extend(rows)
        eligible.extend(source_eligible)
        receipt = {
            k: spec[k] for k in ("name", "kernel", "version", "manifest_sha256", "output_path")
        }
        receipt.update(
            verified_files=len(manifest["files"]),
            processed_issues=len(source_audits),
            teacher_examples=len(rows),
            all_files_verified=True,
        )
        receipts.append(receipt)
        print(json.dumps({"stage": "training_source_verified", **receipt}), flush=True)
    if set(provenance) != set(tasks) or len(provenance) != plan["expected_issues"]:
        raise ValueError("training_task_coverage_mismatch")
    if len(examples) != plan["teacher_examples"]:
        raise ValueError("training_example_count_mismatch")
    validation = validate_training_examples(examples, tasks, plan["max_tokens"])
    order = {issue: i for i, issue in enumerate(tasks)}
    examples.sort(key=lambda r: (order[r["instance_id"]], r["edit_index"]))
    audits.sort(key=lambda r: order[r["instance_id"]])
    eligible.sort(key=lambda r: order[r["instance_id"]])
    output.mkdir(parents=True, exist_ok=True)
    for name, value in (
        ("split_manifest.json", split),
        ("environment_audits.json", audits),
        ("eligible_tasks.json", eligible),
        ("source_verification.json", receipts),
        ("task_provenance.json", provenance),
        ("training_input_validation.json", validation),
        ("assembly_plan.json", plan),
        (
            "diagnostics.json",
            {
                "example_counts": validation["example_counts"],
                "eligible_counts": dict(Counter(r["split"] for r in eligible)),
            },
        ),
    ):
        save_json(output / name, value)
    for spec, source_path in manifests:
        target = output / "source_manifests" / (spec["name"] + ".json")
        target.parent.mkdir(exist_ok=True)
        target.write_bytes(source_path.read_bytes())
        if file_sha(target) != spec["manifest_sha256"]:
            raise ValueError("training_source_manifest_copy_mismatch")
    for name in ("train", "dev"):
        rows = [r for r in examples if r["split"] == name]
        path = output / f"{name}.jsonl"
        path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
        if [json.loads(line) for line in path.read_text().splitlines()] != rows:
            raise ValueError("training_output_row_mismatch")
    files = {
        p.relative_to(output).as_posix(): file_sha(p) for p in output.rglob("*") if p.is_file()
    }
    save_json(
        output / "input_manifest.json",
        {
            "revision": plan["revision"],
            "config_sha256": digest(plan),
            "source_manifest": {"sources": receipts},
            "files": files,
            "processed_issues": len(provenance),
            "expected_issues": plan["expected_issues"],
            "execution_finished": True,
            "assembly_plan_sha256": digest(plan),
        },
    )
    verify_input_manifest(output, plan["revision"])
    return {
        "all_files_verified": True,
        "source_files_verified": sum(r["verified_files"] for r in receipts),
        "output_files_verified": len(files),
        "source_receipts": receipts,
        "manifest_sha256": file_sha(output / "input_manifest.json"),
        "plan_sha256": digest(plan),
        "processed_issues": len(provenance),
        "teacher_examples": len(examples),
        "environment_verified": len(eligible),
        "execution_finished": True,
        "source_outputs_kept_intact": True,
        "rows_unchanged": True,
        "training_input_validation": validation,
        "training_started": False,
    }
