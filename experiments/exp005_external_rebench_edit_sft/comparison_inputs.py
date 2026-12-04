"""Bind paired evaluation to the complete corpus and the selected final adapter."""

import json
from pathlib import Path


def pinned_comparison_input(policy, manifest_name, verification):
    roots = {
        Path(value).resolve()
        for value in policy["input_dirs"]
        if (Path(value) / manifest_name).is_file()
    }
    matched = [
        root
        for root in sorted(roots)
        if verification.sha(root / manifest_name) == policy["manifest_sha256"]
    ]
    if len(matched) != 1:
        raise ValueError("comparison_input_manifest_missing_or_ambiguous")
    root = matched[0]
    document = json.loads((root / manifest_name).read_text())
    verification.note(
        "comparison_input_manifest_verified",
        force=True,
        kernel=policy["kernel"],
        version=policy["version"],
        manifest_sha256=policy["manifest_sha256"],
    )
    return root, document


def resolve_comparison_inputs(config, verification):
    policy = config["comparison"]
    adapter, adapter_manifest = pinned_comparison_input(
        policy["adapter_input"], "adapter_manifest.json", verification
    )
    expected = policy["adapter_input"]
    if (
        adapter_manifest.get("epoch_complete") is not True
        or adapter_manifest.get("reload_verified") is not True
        or adapter_manifest["training"]["optimizer_steps"] != expected["optimizer_steps"]
        or adapter_manifest["training"]["epoch"] != 1.0
        or adapter_manifest["contract_sha256"] != expected["contract_sha256"]
        or set(adapter_manifest["files"]) != {"adapter_model.safetensors", "adapter_config.json"}
    ):
        raise ValueError("comparison_adapter_incomplete_or_wrong_contract")
    # Check before model serving or starting either condition. package_variant
    # also verifies the copied adapter when preparing the adapter agent.
    for name, sha in adapter_manifest["files"].items():
        verification.check(adapter / name, sha)
    corpus, corpus_manifest = pinned_comparison_input(
        policy["corpus_input"], "input_manifest.json", verification
    )
    expected_count = policy["corpus_input"]["expected_issues"]
    if (
        corpus_manifest.get("execution_finished") is not True
        or corpus_manifest["processed_issues"] != expected_count
        or corpus_manifest["expected_issues"] != expected_count
        or corpus_manifest["revision"] != config["external_data"]["revision"]
    ):
        raise ValueError("comparison_corpus_incomplete_or_wrong_revision")
    # The pinned corpus manifest already binds the independently verified
    # assembly. Only this metadata file is consumed by comparison.
    verification.check(
        corpus / "eligible_tasks.json", corpus_manifest["files"]["eligible_tasks.json"]
    )
    eligible = json.loads((corpus / "eligible_tasks.json").read_text())
    if len({row["instance_id"] for row in eligible}) != len(eligible):
        raise ValueError("comparison_duplicate_eligible_task")
    confirm = [row for row in eligible if row["split"] == "confirm"]
    if len(confirm) != policy["expected_confirmation_tasks"]:
        raise ValueError("comparison_confirmation_denominator_changed")
    confirm_repos = {row["repo"] for row in confirm}
    train_repos = {row["repo"] for row in eligible if row["split"] in {"train", "dev"}}
    if confirm_repos & train_repos:
        raise ValueError("comparison_confirmation_repository_overlap")
    verification.note(
        "comparison_inputs_verified",
        force=True,
        adapter_steps=expected["optimizer_steps"],
        confirmation_tasks=len(confirm),
    )
    return adapter, corpus, corpus_manifest, confirm


def comparison_model_files(root, verification):
    root = Path(root)
    if not root.is_dir():
        raise ValueError("comparison_model_directory_missing")
    verification.note("comparison_model_verification_start", force=True, directory=str(root))
    result = {
        str(path.relative_to(root)): verification.sha(path)
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }
    if not result:
        raise ValueError("comparison_model_directory_empty")
    verification.note("comparison_model_verification_complete", force=True, files=len(result))
    return result
