# %% [markdown]
# # exp005: assemble the verified teacher corpus for training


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


def validate_rows(rows, max_tokens):
    if not rows:
        raise ValueError("empty_training_split")
    for row in rows:
        ids, labels, mask = (row[key] for key in ("input_ids", "labels", "attention_mask"))
        if not (len(ids) == len(labels) == len(mask) <= max_tokens):
            raise ValueError("invalid_token_columns")
        if not any(label != -100 for label in labels[1:]):
            raise ValueError("no_supervised_tokens")
        if any(label not in (-100, token) for label, token in zip(labels, ids, strict=True)):
            raise ValueError("labels_do_not_match_tokens")


def verify_input_manifest(root, expected_revision=None, verification=None):
    root = Path(root)
    manifest = json.loads((root / "input_manifest.json").read_text())
    if expected_revision and manifest["revision"] != expected_revision:
        raise ValueError("input_revision_mismatch")
    for name, expected in manifest["files"].items():
        path = (root / name).resolve()
        if not path.is_relative_to(root.resolve()):
            raise ValueError("manifest_path_traversal")
        if verification is not None:
            actual = verification.sha(path)
        else:
            with path.open("rb") as stream:
                actual = hashlib.file_digest(stream, "sha256").hexdigest()
        if actual != expected:
            raise ValueError(f"input_content_mismatch: {name}")
    return manifest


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


# %% [markdown]
# ## Assemble fixed outputs and validate the training input

# %%
if __name__ == "__main__":
    if not Path("/kaggle/working").is_dir():
        raise RuntimeError("Corpus assembly must run on Kaggle")
    ENTRY = yaml.safe_load(Path("config.yaml").read_text())["corpus_training_input"]
    PLAN = ENTRY["plan"]
    if digest(PLAN) != ENTRY["plan_sha256"]:
        raise ValueError("training_assembly_plan_mismatch")
    print(
        json.dumps({"stage": "training_input_sources", "sources": len(PLAN["sources"])}), flush=True
    )
    SOURCES = locate_training_sources("/kaggle/input", PLAN["sources"])
    OUTPUT = Path("artifacts/training_corpus")
    PROOF = assemble_training_corpus(SOURCES, OUTPUT, PLAN)
    save_json(Path("artifacts/training_input_verification.json"), PROOF)

# %% [markdown]
# ## Verified input receipt; training has not started

# %%
if __name__ == "__main__":
    print(json.dumps({"stage": "training_input_verified", **PROOF}), flush=True)
