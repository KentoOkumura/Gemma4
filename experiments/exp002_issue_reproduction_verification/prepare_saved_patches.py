"""Verify original version 4 evidence and export unchanged patches for CPU rescoring."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import yaml

EXP = Path(__file__).resolve().parent
ROOT = EXP.parents[1]


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def prepare():
    source = EXP / "artifacts/kaggle_v4/artifacts"
    output = EXP / "artifacts/saved_patch_input"
    config_path = EXP / "config.yaml"
    config = yaml.safe_load(config_path.read_text())
    previous = json.loads((EXP / "metrics.json").read_text())["evidence"]["development_evaluation"]
    for name, digest in previous["output_file_sha256"].items():
        if sha(source / name) != digest:
            raise ValueError(f"Original version 4 output changed: {name}")
    sealed = json.loads((source / "checkpoint_sha256.json").read_text())
    for name, digest in sealed.items():
        path = source / name
        if not path.resolve().is_relative_to(source.resolve()) or sha(path) != digest:
            raise ValueError(f"Original checkpoint changed: {name}")
    task_path = ROOT / "data/raw/tasks.jsonl"
    if sha(task_path) != config["validation"]["tasks_sha256"]:
        raise ValueError("Original public tasks changed")
    tasks = [json.loads(line) for line in task_path.read_text().splitlines()]
    rows = json.loads((source / "task_results.json").read_text())
    if [row["instance_id"] for row in rows] != [task["instance_id"] for task in tasks]:
        raise ValueError("Original patch order, identity or count changed")
    if len(rows) != config["validation"]["denominator"]:
        raise ValueError("Original denominator changed")
    records = []
    for row, task in zip(rows, tasks, strict=True):
        key = hashlib.sha256(row["instance_id"].encode()).hexdigest()[:24]
        directory = source / "tasks" / key / "agent/attempt_001"
        patch = directory / "agent.patch"
        if row["state"] != "finished" or row["repo"] != task["repo"]:
            raise ValueError("Unfinished original attempt or changed repository")
        if (
            patch.read_bytes() != row["agent_patch"].encode()
            or sha(patch) != row["agent_patch_sha256"]
        ):
            raise ValueError("Original patch bytes changed")
        if json.loads((directory / "result.json").read_text()) != row:
            raise ValueError("Original result differs from checkpoint")
        records.append(
            {
                "instance_id": row["instance_id"],
                "repo": row["repo"],
                "agent_patch": row["agent_patch"],
                "agent_patch_sha256": row["agent_patch_sha256"],
                "old_resolved": row["resolved"],
                "old_outcome": row["outcome"],
                "original_result_sha256": sha(directory / "result.json"),
            }
        )
    payload = {
        "schema_version": 1,
        "source_kernel": "kentookumura/exp002-issue-reproduction-verification-inference",
        "source_kernel_version": 4,
        "tasks_sha256": sha(task_path),
        "original_results_sha256": sha(source / "task_results.json"),
        "original_checkpoint_sha256": sha(source / "checkpoint_sha256.json"),
        "original_manifest_sha256": sha(source / "manifest.json"),
        "records": records,
    }
    output.mkdir(parents=True, exist_ok=True)
    input_path = output / "saved_patches.json"
    encoded = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    if input_path.exists() and input_path.read_text() != encoded:
        raise ValueError("Refusing to replace a different saved patch input")
    input_path.write_text(encoded)
    (output / "dataset-metadata.json").write_text(
        json.dumps(
            {
                "id": "kentookumura/gemma4-exp002-saved-patches",
                "title": "Gemma4 exp002 saved patches",
                "licenses": [{"name": "Other"}],
            },
            indent=2,
        )
        + "\n"
    )
    config["runtime"]["rescore"]["saved_patch_rescoring"] = {
        "input_dir": "/kaggle/input/datasets/kentookumura/gemma4-exp002-saved-patches",
        "input_sha256": sha(input_path),
        "source_kernel": payload["source_kernel"],
        "source_kernel_version": 4,
        "original_results_sha256": payload["original_results_sha256"],
    }
    config_path.write_text(yaml.safe_dump(config, allow_unicode=True, sort_keys=False, width=1000))
    report = {
        "patch_count": len(records),
        "original_checkpoint_files_verified": len(sealed),
        "old_resolved": sum(row["old_resolved"] for row in records),
        "input_sha256": sha(input_path),
        "generation_config_sha256": config["comparison"]["generation_config_sha256"],
    }
    (EXP / "artifacts/saved_patch_input_validation.json").write_text(
        json.dumps(report, indent=2) + "\n"
    )
    print(json.dumps(report))


if __name__ == "__main__":
    prepare()
