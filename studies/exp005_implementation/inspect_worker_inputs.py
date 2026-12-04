"""Summarize local checkpoint metadata; no artifact bodies or network operations."""

import json
from pathlib import Path

import yaml

experiment = Path(__file__).resolve().parents[2] / "experiments/exp005_external_rebench_edit_sft"
value = yaml.safe_load((experiment / "config.yaml").read_text())
external = value["external_data"]
print(
    json.dumps(
        {
            "dirs": external["dependency_dirs"],
            "pinned": len(external["dependency_part_manifests"]),
            "worker_runtime": value["runtime"]["kaggle"]["deps_worker_005"],
        },
        indent=2,
    )
)
for receipt_path in sorted((experiment / "artifacts/kaggle_metadata").glob("*-preserved.json")):
    receipt = json.loads(receipt_path.read_text())
    manifest_path = receipt_path.with_name(receipt_path.name.replace("-preserved", "-manifest"))
    if not manifest_path.exists():
        print("MISSING", manifest_path.name)
        continue
    manifest = json.loads(manifest_path.read_text())
    print(
        json.dumps(
            {
                "path": manifest_path.name,
                "partition": manifest.get("task_partition"),
                "processed": manifest["processed_issues"],
                "receipts": sum(
                    name.startswith("dependency_receipts/") for name in manifest["files"]
                ),
            }
        )
    )
