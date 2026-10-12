"""Verify original v2 patches and export only those patches for CPU rescoring."""

import hashlib
import json
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp001_budget_fit_baseline"
SOURCE = EXP / "artifacts/kaggle_v2/artifacts"
OUTPUT = EXP / "artifacts/saved_patch_input"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


checksums = json.loads((SOURCE / "checkpoint_sha256.json").read_text())
for name, digest in checksums.items():
    path = SOURCE / name
    if not path.resolve().is_relative_to(SOURCE.resolve()) or sha(path) != digest:
        raise ValueError(f"Original v2 evidence changed: {name}")
rows = json.loads((SOURCE / "task_results.json").read_text())
tasks_path = ROOT / "data/raw/tasks.jsonl"
tasks = [json.loads(line) for line in tasks_path.read_text().splitlines()]
if [row["instance_id"] for row in rows] != [task["instance_id"] for task in tasks]:
    raise ValueError("Original patch order or task identity differs")
patches = []
for row in rows:
    key = hashlib.sha256(row["instance_id"].encode()).hexdigest()[:24]
    directory = SOURCE / f"tasks/{key}/agent/attempt_001"
    patch_path = directory / "agent.patch"
    if row["state"] != "finished" or patch_path.read_text() != row["agent_patch"]:
        raise ValueError("Unfinished or modified original patch")
    if sha(patch_path) != row["agent_patch_sha256"]:
        raise ValueError("Original patch digest differs")
    patches.append(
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
OUTPUT.mkdir(parents=True, exist_ok=True)
payload = {
    "schema_version": 1,
    "source_kernel": "kentookumura/exp001-budget-fit-baseline-inference",
    "source_kernel_version": 2,
    "tasks_sha256": sha(tasks_path),
    "original_results_sha256": sha(SOURCE / "task_results.json"),
    "original_checkpoint_sha256": sha(SOURCE / "checkpoint_sha256.json"),
    "original_manifest_sha256": sha(SOURCE / "manifest.json"),
    "records": patches,
}
path = OUTPUT / "saved_patches.json"
path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
(OUTPUT / "dataset-metadata.json").write_text(
    json.dumps(
        {
            "id": "kentookumura/gemma4-exp001-saved-patches",
            "title": "Gemma4 exp001 saved patches",
            "licenses": [{"name": "Other"}],
        },
        indent=2,
    )
    + "\n"
)
config_path = EXP / "config.yaml"
config = yaml.safe_load(config_path.read_text())
if "rescore" not in config["experiment"]["notebooks"]:
    config["experiment"]["notebooks"].append("rescore")
config["runtime"]["kaggle"]["rescore"] = {
    **config["runtime"]["kaggle"]["audit"],
    "dataset_sources": [
        "metric/gemma-4-developer-agent-wheelhouse",
        "kentookumura/gemma4-exp001-evaluation-wheels",
        "kentookumura/gemma4-exp001-environment-audit",
        "kentookumura/gemma4-exp001-saved-patches",
    ],
}
config["runtime"]["saved_patch_rescoring"] = {
    "input_dir": "/kaggle/input/datasets/kentookumura/gemma4-exp001-saved-patches",
    "input_sha256": sha(path),
    "source_kernel_version": 2,
    "source_kernel": payload["source_kernel"],
    "original_results_sha256": payload["original_results_sha256"],
}
config_path.write_text(yaml.safe_dump(config, allow_unicode=True, sort_keys=False, width=1000))
print(
    json.dumps(
        {
            "patch_count": len(patches),
            "verified_original_files": len(checksums),
            "input_sha256": sha(path),
            "old_resolved": sum(row["old_resolved"] for row in patches),
        }
    )
)
