# %% [markdown]
# # exp005: verify and preserve data v5
# Verify every saved file, task contract and teacher aggregate, then divide only unprocessed tasks.


# %% [markdown]
# ## 1. Imports and configuration


# %%
from __future__ import annotations

import hashlib
import json
import shutil
from collections import Counter
from pathlib import Path, PurePosixPath

import yaml

# %% [markdown]
# ## 2. File and checkpoint validation


# %%


def digest(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()


def file_sha(path):
    result = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def save_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")
    temporary.replace(path)


def resume_issue(directory, contract, inherited_contract=None):
    directory = Path(directory)
    receipt = directory / "issue_checkpoint.json"
    if not receipt.exists():
        return None
    checkpoint = json.loads(receipt.read_text())
    expected = contract
    if inherited_contract is not None:
        if any(contract[key] != inherited_contract[key] for key in ("task", "input")):
            raise ValueError("issue_resume_inherited_identity_mismatch")
        expected = inherited_contract
    if checkpoint["contract"] != expected:
        raise ValueError("issue_resume_contract_mismatch")
    for name, expected in checkpoint["files"].items():
        if file_sha(safe_path(directory, name)) != expected:
            raise ValueError("issue_resume_content_mismatch")
    audit = json.loads((directory / "audit.json").read_text())
    examples = json.loads((directory / "examples.json").read_text())
    if examples and not audit.get("environment_verified"):
        raise ValueError("failed_issue_has_teacher_examples")
    return audit, examples


def safe_path(root, name):
    relative = PurePosixPath(name)
    if relative.is_absolute() or ".." in relative.parts or ".git" in relative.parts:
        raise ValueError(f"Unsafe source path: {name}")
    result = (Path(root) / name).resolve()
    if not result.is_relative_to(Path(root).resolve()):
        raise ValueError(f"Source path escapes workspace: {name}")
    return result


# %%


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


# %% [markdown]
# ## 3. Saved corpus and exact task partition validation


# %%


def partition_corpus_tasks(tasks, retained_ids, worker_count):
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
    remaining = [issue for issue in ids if issue not in retained_set]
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
    return {
        "expected_issues": len(ids),
        "retained_tasks": retained,
        "retained_task_ids_sha256": digest(retained),
        "remaining_issues": len(remaining),
        "task_order_sha256": digest(ids),
        "groups": groups,
    }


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


# %% [markdown]
# ## 4. Locate the version-pinned input and verify all files


# %%
if __name__ == "__main__":
    if not Path("/kaggle/working").is_dir():
        raise RuntimeError("Full corpus verification must run on Kaggle")
    CONFIG = yaml.safe_load(Path("config.yaml").read_text())
    ENTRY = CONFIG["external_data"]["corpus_parallel"]
    if digest(ENTRY["plan"]) != ENTRY["plan_sha256"]:
        raise ValueError("Corpus parallel plan changed")
    SOURCE = locate_corpus_manifest("/kaggle/input", ENTRY["plan"]["source_manifest_sha256"])
    print(
        json.dumps({"stage": "corpus_snapshot_start", "source_version": 5, "source": str(SOURCE)}),
        flush=True,
    )
    PROOF = preserve_completed_corpus(SOURCE, Path("artifacts/corpus_saved"), ENTRY["plan"])


# %% [markdown]
# ## 5. Publish verification and partition counts


# %%
if __name__ == "__main__":
    print(json.dumps(PROOF), flush=True)
