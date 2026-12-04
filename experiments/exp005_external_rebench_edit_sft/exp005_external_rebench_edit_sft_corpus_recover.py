# %% [markdown]
# # exp005: preserve data v4 results through output API URLs
# Retrieve files on Kaggle and verify every sealed task before reuse.


# %% [markdown]
# ## 1. Imports and pinned configuration


# %%
from __future__ import annotations

import gzip
import hashlib
import json
import shutil
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit

import requests
import yaml

# %% [markdown]
# ## 2. File and checkpoint contracts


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


# %% [markdown]
# ## 3. Verified private catalog and bounded retrieval


# %%


def read_corpus_catalog(input_root, transport):
    """Read one SHA-pinned catalog from a read-only Kaggle Dataset input."""
    root = Path(input_root).resolve()
    name = transport["catalog_filename"]
    if Path(name).name != name:
        raise ValueError("corpus_catalog_invalid_filename")
    matches = list(root.rglob(name))
    if len(matches) != 1 or not matches[0].resolve().is_relative_to(root):
        raise ValueError("corpus_catalog_input_ambiguous_or_missing")
    source = matches[0]
    if source.stat().st_size > 8_000_000 or file_sha(source) != transport["catalog_sha256"]:
        raise ValueError("corpus_catalog_sha_or_size_mismatch")
    compression = transport.get("catalog_compression", "gzip")
    if compression not in {"gzip", "none"}:
        raise ValueError("corpus_catalog_invalid_compression")
    opener = gzip.open if compression == "gzip" else open
    with opener(source, "rb") as stream:
        content = stream.read(32_000_001)
    if len(content) > 32_000_000:
        raise ValueError("corpus_catalog_expanded_size_limit")
    return json.loads(content)


def download_corpus_source(catalog, output, plan, session=None):
    """Download only sealed tasks; suppress URLs in all errors and progress logs."""
    output = Path(output)
    if output.exists() and any(output.iterdir()):
        raise ValueError("corpus_download_destination_not_empty")
    if (
        catalog["kernel"] != plan["source_kernel"]
        or catalog["version"] != plan["source_version"]
        or catalog["plan_sha256"] != digest(plan)
    ):
        raise ValueError("corpus_download_version_mismatch")
    session = requests.Session() if session is None else session
    received = 0
    files = catalog["files"]

    def fetch(name, limit, expected=None):
        nonlocal received
        url = files.get("artifacts/corpus/" + name)
        if not url:
            raise ValueError("corpus_download_required_file_missing")
        parsed = urlsplit(url)
        if (
            parsed.scheme != "https"
            or parsed.hostname != "www.kaggleusercontent.com"
            or parsed.username
        ):
            raise ValueError("corpus_download_unexpected_host")
        target = safe_path(output, name)
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_suffix(target.suffix + ".partial")
        count = 0
        try:
            with session.get(url, stream=True, timeout=(30, 120)) as response:
                if response.status_code != 200:
                    raise ValueError("corpus_download_http_status_" + str(response.status_code))
                with temporary.open("wb") as stream:
                    for block in response.iter_content(1024 * 1024):
                        count += len(block)
                        received += len(block)
                        if count > limit or received > plan["maximum_bytes"]:
                            raise ValueError("corpus_download_size_limit")
                        stream.write(block)
            if expected and file_sha(temporary) != expected:
                raise ValueError("corpus_download_sha_mismatch")
            temporary.replace(target)
        except requests.RequestException:
            temporary.unlink(missing_ok=True)
            raise RuntimeError("corpus_download_request_failed") from None
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise
        return target

    split = json.loads(fetch("split_manifest.json", plan["maximum_bytes"]).read_text())
    tasks = split["tasks"]
    rows = plan["observed_results"]
    if (
        len(tasks) != plan["expected_issues"]
        or len({t["instance_id"] for t in tasks}) != len(tasks)
        or [t["instance_id"] for t in tasks[: len(rows)]] != [r["instance_id"] for r in rows]
    ):
        raise ValueError("corpus_download_task_order_mismatch")
    for index, task in enumerate(tasks[: len(rows)], 1):
        prefix = "task_audits/" + task["instance_id"] + "/"
        checkpoint = json.loads(fetch(prefix + "issue_checkpoint.json", 2_000_000).read_text())
        if checkpoint["contract"] != {"task": digest(task), **plan["contract"]}:
            raise ValueError("corpus_download_checkpoint_contract_mismatch")
        if not {"audit.json", "examples.json"} <= checkpoint["files"].keys():
            raise ValueError("corpus_download_required_files_missing")
        for name, expected in checkpoint["files"].items():
            # Validate within the task root, before joining to its prefix.
            safe_path(output / "task_audits" / task["instance_id"], name)
            fetch(prefix + name, plan["maximum_bytes"], expected)
        if index % 25 == 0:
            print(
                json.dumps(
                    {"stage": "corpus_download_progress", "issues": index, "bytes": received}
                ),
                flush=True,
            )
    print(
        json.dumps({"stage": "corpus_download_complete", "issues": len(rows), "bytes": received}),
        flush=True,
    )
    return output


# %% [markdown]
# ## 4. Validate version-specific inputs


# %%
if __name__ == "__main__":
    if not Path("/kaggle/working").is_dir():
        raise RuntimeError("Full preservation must run on Kaggle")
    CONFIG = yaml.safe_load(Path("config.yaml").read_text())
    ENTRY = CONFIG["external_data"]["corpus_recovery"]
    PLAN = ENTRY["plan"]
    if digest(PLAN) != ENTRY["plan_sha256"]:
        raise ValueError("Recovery plan changed")
    CATALOG = read_corpus_catalog(Path("/kaggle/input"), ENTRY["transport"])
    print(
        json.dumps({"stage": "corpus_catalog_verified", "files": len(CATALOG["files"])}), flush=True
    )


# %% [markdown]
# ## 5. Retrieve, preserve, and verify sealed results


# %%
if __name__ == "__main__":
    SOURCE = download_corpus_source(CATALOG, Path("/tmp/data_v4_recovery"), PLAN)
    PROOF = preserve_corpus(SOURCE, Path("artifacts/corpus_recovery"), PLAN)


# %% [markdown]
# ## 6. Verification receipt


# %%
if __name__ == "__main__":
    print(json.dumps(PROOF), flush=True)
