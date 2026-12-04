# %% [markdown]
# # exp005: verify four new outputs and the previously preserved corpus


# %% [markdown]
# ## 1. Imports and configuration


# %%
from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path, PurePosixPath

import yaml

# %% [markdown]
# ## 2. File hashes and sealed task contracts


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
# ## 3. Verify every generation and preserve its evidence


# %%


def locate_corpus_manifest(input_root, expected_sha256):
    paths = [
        path
        for path in Path(input_root).rglob("input_manifest.json")
        if file_sha(path) == expected_sha256
    ]
    if len(paths) != 1:
        raise ValueError("corpus_pinned_manifest_missing_or_ambiguous")
    return paths[0].parent


# %%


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


# %% [markdown]
# ## Full-file verification of pinned published outputs

# %%
if __name__ == "__main__":
    if not Path("/kaggle/working").is_dir():
        raise RuntimeError("Full verification must run on Kaggle")
    ENTRY = yaml.safe_load(Path("config.yaml").read_text())["output_verification"]
    PLAN = ENTRY["plan"]
    if digest(PLAN) != ENTRY["plan_sha256"]:
        raise ValueError("verification_plan_mismatch")
    print(
        json.dumps({"stage": "verification_inputs_start", "plan_sha256": digest(PLAN)}), flush=True
    )
    SOURCES = [
        locate_corpus_manifest("/kaggle/input", spec["manifest_sha256"]) for spec in PLAN["sources"]
    ]
    PROOF = verify_generations(SOURCES, PLAN)
    save_json(Path("artifacts/output_verification/verification.json"), PROOF)

# %% [markdown]
# ## Receipt

# %%
if __name__ == "__main__":
    print(json.dumps(PROOF), flush=True)
