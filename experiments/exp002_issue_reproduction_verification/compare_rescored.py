"""Compare unchanged saved patches under the same audited CPU evaluation policy."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

import yaml

EXP = Path(__file__).resolve().parent
SHARED_FIELDS = (
    "tasks_sha256",
    "task_ids",
    "audit_sha256",
    "repair_source_sha256",
    "python",
    "official_versions",
    "model_generation_run",
)
GENERATION_FIELDS = (
    "tasks_sha256",
    "task_ids",
    "gpus",
    "python",
    "official_versions",
    "installed_versions",
    "inputs",
    "wheelhouse",
    "model",
)


def load(path):
    return json.loads(Path(path).read_text())


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def validate_checkpoint(output):
    sealed = load(output / "checkpoint_sha256.json")
    for name, digest in sealed.items():
        path = output / name
        if not path.resolve().is_relative_to(output.resolve()) or sha(path) != digest:
            raise ValueError(f"Missing or changed CPU evidence: {name}")
    return len(sealed)


def common_conditions(parent, current):
    for field in SHARED_FIELDS:
        if field not in parent or field not in current or parent[field] != current[field]:
            raise ValueError(f"Rescoring conditions differ: {field}")
    if parent["model_generation_run"] is not False:
        raise ValueError("Rescoring must not include fresh model generation")


def pair_results(ids, parent_rows, current_rows):
    if len(set(ids)) != len(ids):
        raise ValueError("Duplicate task IDs")
    for rows in (parent_rows, current_rows):
        if [row["instance_id"] for row in rows] != ids:
            raise ValueError("Task result order, count or identity changed")
    paired = []
    for before, after in zip(parent_rows, current_rows, strict=True):
        if before["repo"] != after["repo"]:
            raise ValueError("Task repository changed")
        old = before["state"] == "finished" and before["resolved"] is True
        new = after["state"] == "finished" and after["resolved"] is True
        complete = before["state"] == after["state"] == "finished"
        category = (
            "incomplete"
            if not complete
            else "gained"
            if new and not old
            else "lost"
            if old and not new
            else "both_resolved"
            if old
            else "neither_resolved"
        )
        paired.append(
            {
                "instance_id": before["instance_id"],
                "repo": before["repo"],
                "parent_resolved": old,
                "current_resolved": new,
                "category": category,
                "parent_outcome": before.get("outcome"),
                "current_outcome": after.get("outcome"),
            }
        )
    return paired


def read_run(package, experiment, original_version, expected):
    output = package / "artifacts"
    verified = validate_checkpoint(output)
    manifest = load(output / "rescoring_manifest.json")
    if sha(package / f"{experiment.name}_rescore.py") != manifest["source_sha256"]:
        raise ValueError("Executed source differs from manifest")
    if sha(package / "config.yaml") != manifest["config_sha256"]:
        raise ValueError("Executed config differs from manifest")
    for field, digest in expected.items():
        if manifest[field] != digest:
            raise ValueError(f"Executed {field} differs from the approved run")
    config = yaml.safe_load((package / "config.yaml").read_text())
    if "rescore" in config["runtime"]:
        config["runtime"].update(config["runtime"].pop("rescore"))
    cache = output / "reused_environment_audit.json"
    if sha(cache) != manifest["audit_sha256"]:
        raise ValueError("Reused audit cache changed")
    audit = load(cache)
    policy = config["runtime"]["evaluation_environment"]
    excluded = {"audit_dir", "audit_sha256"}
    if {k: v for k, v in policy.items() if k not in excluded} != {
        k: v for k, v in audit["manifest"]["environment"].items() if k not in excluded
    }:
        raise ValueError("Rescoring policy differs from the audited policy")
    if audit["summary"]["gold_pass"] != len(manifest["task_ids"]):
        raise ValueError("Reference patch audit is not fully passing")
    original = experiment / f"artifacts/kaggle_v{original_version}/artifacts"
    provenance = manifest["original_generation"]
    for filename, field in (
        ("task_results.json", "original_results_sha256"),
        ("checkpoint_sha256.json", "original_checkpoint_sha256"),
        ("manifest.json", "original_manifest_sha256"),
    ):
        if sha(original / filename) != provenance[field]:
            raise ValueError(f"Original generation changed: {filename}")
    if provenance["source_kernel_version"] != original_version:
        raise ValueError("Original generation version changed")
    original_rows = load(original / "task_results.json")
    rows = load(output / "rescoring_task_results.json")
    if [row["instance_id"] for row in rows] != manifest["task_ids"]:
        raise ValueError("Rescoring task order or count changed")
    for before, after in zip(original_rows, rows, strict=True):
        if (
            before["instance_id"] != after["instance_id"]
            or before["agent_patch"] != after["agent_patch"]
        ):
            raise ValueError("Saved patch identity or bytes changed")
        key = hashlib.sha256(after["instance_id"].encode()).hexdigest()[:24]
        attempt = output / "tasks" / key / "agent/attempt_001"
        if (
            load(attempt / "result.json") != after
            or sha(attempt / "agent.patch") != before["agent_patch_sha256"]
        ):
            raise ValueError("CPU first attempt differs from the original patch")
    return manifest, rows, config, verified


def compare(parent_package, current_package, version):
    config = yaml.safe_load((EXP / "config.yaml").read_text())
    frozen = EXP / config["rescoring_comparison"]["parent_contract"]
    if sha(frozen) != config["rescoring_comparison"]["parent_contract_sha256"]:
        raise ValueError("Frozen parent rescoring contract changed")
    contract = load(frozen)
    parent_exp = EXP.parent / config["rescoring_comparison"]["parent"]
    for filename, key in (
        ("rescoring_manifest.json", "parent_manifest_sha256"),
        ("rescoring_summary.json", "parent_summary_sha256"),
        ("checkpoint_sha256.json", "parent_checkpoint_sha256"),
    ):
        if sha(parent_package / "artifacts" / filename) != contract[key]:
            raise ValueError(f"Frozen parent CPU evidence changed: {filename}")
    run = load(EXP / "metrics.json")["evidence"]["saved_patch_rescoring"]["runs"][
        f"rescore_v{version}"
    ]
    parent, before, parent_config, parent_verified = read_run(
        parent_package,
        parent_exp,
        2,
        {
            "source_sha256": contract["parent_source_sha256"],
            "config_sha256": contract["parent_config_sha256"],
            "repair_source_sha256": contract["repair_source_sha256"],
        },
    )
    current, after, current_config, current_verified = read_run(
        current_package,
        EXP,
        4,
        {
            "source_sha256": run["source_sha256"],
            "config_sha256": run["config_sha256"],
            "repair_source_sha256": contract["repair_source_sha256"],
        },
    )
    common_conditions(parent, current)
    if parent_config["agent"]["evaluation"] != current_config["agent"]["evaluation"]:
        raise ValueError("Per-command evaluation limits differ")
    generation_parent = load(parent_exp / "artifacts/kaggle_v2/artifacts/manifest.json")["contract"]
    generation_current = load(EXP / "artifacts/kaggle_v4/artifacts/manifest.json")["contract"]
    for field in GENERATION_FIELDS:
        if generation_parent[field] != generation_current[field]:
            raise ValueError(f"Original generation conditions differ: {field}")
    for name in ("agent.yaml", "configs/sampling.yaml", "eval_config.yaml"):
        if (
            generation_parent["agent_file_sha256"][name]
            != generation_current["agent_file_sha256"][name]
        ):
            raise ValueError(f"Original non-prompt agent file differs: {name}")
    paired = pair_results(parent["task_ids"], before, after)
    counts = dict(Counter(row["category"] for row in paired))
    report = {
        "evaluation_kind": "saved_patches_rescored_on_public_tasks",
        "denominator": len(paired),
        "primary_attempt": 1,
        "comparison_complete": counts.get("incomplete", 0) == 0,
        "parent_resolved": sum(row["parent_resolved"] for row in paired),
        "current_resolved": sum(row["current_resolved"] for row in paired),
        "paired_counts": counts,
        "tasks": paired,
        "by_repo": {
            repo: dict(Counter(row["category"] for row in paired if row["repo"] == repo))
            for repo in sorted({row["repo"] for row in paired})
        },
        "shared_evaluation_conditions_matched": True,
        "fresh_generation_performance_measured": False,
        "parent_checkpoint_files_verified": parent_verified,
        "current_checkpoint_files_verified": current_verified,
        "evidence_sha256": {
            "parent_manifest": sha(parent_package / "artifacts/rescoring_manifest.json"),
            "current_manifest": sha(current_package / "artifacts/rescoring_manifest.json"),
        },
    }
    if report["denominator"] != 129 or report["parent_resolved"] != contract["parent_resolved"]:
        raise ValueError("Original task denominator or parent score changed")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--parent-dir", required=True, type=Path)
    parser.add_argument("--current-dir", required=True, type=Path)
    parser.add_argument("--version", required=True, type=int)
    args = parser.parse_args()
    report = compare(args.parent_dir, args.current_dir, args.version)
    destination = EXP / f"artifacts/rescored_parent_comparison_v{args.version}.json"
    destination.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps({key: value for key, value in report.items() if key != "tasks"}, indent=2))
