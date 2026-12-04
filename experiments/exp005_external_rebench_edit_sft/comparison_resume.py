"""Verify preserved comparison results and permit only an explicit source migration."""

import copy
import hashlib
import json
import shutil
from pathlib import Path, PurePosixPath

from evaluation import comparison_files, seal_comparison


def comparison_safe_file(root, name):
    relative = PurePosixPath(name)
    if relative.is_absolute() or ".." in relative.parts or not relative.parts:
        raise ValueError("unsafe_comparison_path")
    path = Path(root) / relative
    if path.is_symlink() or not path.resolve().is_relative_to(Path(root).resolve()):
        raise ValueError("comparison_path_escape")
    return path


def comparison_file_digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def comparison_saved_records(root, contract):
    records = {}
    seen = set()
    for path in sorted(Path(root).glob("repeat_*/**/result.json")):
        relative = path.relative_to(root)
        parts = relative.parts
        if len(parts) != 7 or parts[0] != "repeat_01" or parts[4] not in {"agent", "external"}:
            raise ValueError("unexpected_comparison_result_path")
        if parts[1] not in {"base", "adapter"} or parts[5] != "attempt_001":
            raise ValueError("unexpected_comparison_attempt")
        value = json.loads(path.read_text())
        expected = contract["public_ids" if parts[4] == "agent" else "confirm_ids"]
        identity = (parts[1], parts[4], value["instance_id"])
        if identity in seen or value["instance_id"] not in expected:
            raise ValueError("unexpected_or_duplicate_comparison_result")
        if value["state"] not in {"finished", "completed"}:
            raise ValueError("unfinished_comparison_result")
        if not (path.parent / "started.json").is_file():
            raise ValueError("comparison_result_start_missing")
        seen.add(identity)
        group = parts[1] + "/" + ("public" if parts[4] == "agent" else "external")
        records.setdefault(group, []).append(value["instance_id"])
    starts = list(Path(root).glob("repeat_*/**/started.json"))
    if len(starts) != len(seen):
        raise ValueError("interrupted_comparison_attempt")
    return {key: sorted(value) for key, value in records.items()}


def comparison_contract_migration(previous, current, policy):
    if previous["source_sha256"] != policy["previous_source_sha256"]:
        raise ValueError("unexpected_previous_comparison_source")
    if current["source_sha256"] != policy["resumed_source_sha256"]:
        raise ValueError("unexpected_resumed_comparison_source")
    comparable = copy.deepcopy(current)
    comparable["source_sha256"] = previous["source_sha256"]
    comparable["config"]["comparison"].pop("resume_input", None)
    notebooks = comparable["config"]["experiment"]["notebooks"]
    old_notebooks = previous["config"]["experiment"]["notebooks"]
    if notebooks != old_notebooks:
        if notebooks != [*old_notebooks, policy["preservation_kind"]]:
            raise ValueError("unexpected_comparison_notebooks")
        comparable["config"]["experiment"]["notebooks"] = old_notebooks
    if comparable != previous:
        raise ValueError("comparison_scientific_contract_changed")


def initialize_preserved_comparison(output, current, policy, verification):
    candidates = {
        Path(name).resolve()
        for name in policy["input_dirs"]
        if (Path(name) / "verification.json").is_file()
    }
    matches = [
        root
        for root in sorted(candidates)
        if verification.sha(root / "verification.json") == policy["verification_sha256"]
    ]
    if len(matches) != 1:
        raise ValueError("comparison_preservation_missing_or_ambiguous")
    root = matches[0]
    receipt = json.loads((root / "verification.json").read_text())
    if not receipt["all_files_verified"] or receipt["source_version"] != policy["source_version"]:
        raise ValueError("comparison_preservation_not_verified")
    if receipt["source_kernel"] != policy["source_kernel"]:
        raise ValueError("comparison_preservation_wrong_source")
    verification.check(root / "preservation_manifest.json", receipt["manifest_sha256"])
    files = json.loads((root / "preservation_manifest.json").read_text())["files"]
    for index, (name, expected) in enumerate(sorted(files.items()), 1):
        path = comparison_safe_file(root, name)
        if not path.is_file() or path.stat().st_size != expected["bytes"]:
            raise ValueError("comparison_preservation_size_mismatch")
        verification.check(path, expected["sha256"])
        if index % 100 == 0 or index == len(files):
            verification.note(
                "comparison_resume_files_verified", force=True, files=index, total_files=len(files)
            )
    previous_root = root / "comparison"
    previous = json.loads((previous_root / "comparison_manifest.json").read_text())
    if (
        comparison_file_digest(previous_root / "comparison_manifest.json")
        != policy["previous_manifest_sha256"]
    ):
        raise ValueError("comparison_previous_manifest_mismatch")
    comparison_contract_migration(previous, current, policy)
    actual = comparison_files(previous_root)
    if actual != json.loads((previous_root / "comparison_sha256.json").read_text()):
        raise ValueError("comparison_preservation_inventory_mismatch")
    records = comparison_saved_records(previous_root, previous)
    if (
        records != receipt["records"]
        or {k: len(v) for k, v in records.items()} != policy["expected_records"]
    ):
        raise ValueError("comparison_preserved_record_count_mismatch")
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    if any(output.iterdir()):
        raise ValueError("comparison_resume_destination_not_empty")
    for name, expected in actual.items():
        destination = comparison_safe_file(output, name)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(previous_root / name, destination)
        if comparison_file_digest(destination) != expected:
            raise ValueError("comparison_resume_copy_mismatch")
    inherited = {
        name: digest
        for name, digest in actual.items()
        if name.startswith("repeat_") and name.endswith("/result.json")
    }
    (output / "comparison_manifest.json").write_text(json.dumps(current, sort_keys=True))
    (output / "resume_lineage.json").write_text(
        json.dumps(
            dict(
                previous_contract=previous,
                preservation=receipt,
                migration=policy,
                inherited_result_sha256=inherited,
            ),
            sort_keys=True,
        )
    )
    seal_comparison(output)
    verification.note(
        "comparison_resumed",
        force=True,
        inherited_results=len(inherited),
        expected_remaining=policy["remaining_tasks"],
        inherited_counts={k: len(v) for k, v in records.items()},
    )
    return records
