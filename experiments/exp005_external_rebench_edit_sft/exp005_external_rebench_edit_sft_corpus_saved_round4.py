# %% [markdown]
# # exp005: verify four new outputs and the previously preserved corpus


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
        or manifest["execution_finished"]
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


# %% [markdown]
# ## 4. Locate pinned input manifests and run full verification


# %%
if __name__ == "__main__":
    if not Path("/kaggle/working").is_dir():
        raise RuntimeError("Full corpus verification must run on Kaggle")
    CONFIG = yaml.safe_load(Path("config.yaml").read_text())
    ENTRY = CONFIG["external_data"]["corpus_parallel"]["continuation"]
    PLAN = ENTRY["plan"]
    if digest(PLAN) != ENTRY["plan_sha256"]:
        raise ValueError("Merge plan changed")
    print(json.dumps({"stage": "merge_inputs_start", "plan_sha256": digest(PLAN)}), flush=True)
    SOURCES = [
        locate_corpus_manifest("/kaggle/input", spec["manifest_sha256"]) for spec in PLAN["sources"]
    ]
    PROOF = merge_corpora(SOURCES, Path("artifacts/corpus_saved"), PLAN)


# %% [markdown]
# ## 5. Verification receipt and four remaining task ranges; worker001 reserved


# %%
if __name__ == "__main__":
    print(json.dumps(PROOF), flush=True)
