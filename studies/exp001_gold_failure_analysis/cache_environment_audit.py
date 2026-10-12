"""Verify saved audit evidence, then export outcomes without reference patches."""

import argparse
import hashlib
import json
import runpy
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp001_budget_fit_baseline"
parser = argparse.ArgumentParser()
parser.add_argument("--output-dir", required=True)
args = parser.parse_args()
source = EXP / args.output_dir / "artifacts"
checksum = json.loads((source / "audit_checkpoint_sha256.json").read_text())
for name, sha in checksum.items():
    path = source / name
    if not path.resolve().is_relative_to(source.resolve()):
        raise ValueError("Audit evidence path escapes its output directory")
    if hashlib.sha256(path.read_bytes()).hexdigest() != sha:
        raise ValueError(f"Audit evidence changed: {name}")
manifest = json.loads((source / "audit_manifest.json").read_text())
summary = json.loads((source / "environment_summary.json").read_text())
rows = json.loads((source / "environment_results.json").read_text())
nb = runpy.run_path(str(EXP / "exp001_budget_fit_baseline_inference.py"), run_name="cache_check")
if manifest["repair_source_sha256"] != nb["evaluation_source_sha"]():
    raise ValueError("CPU and GPU repair functions differ")
ids = manifest["task_ids"]
if [row["instance_id"] for row in rows] != ids or len(ids) != len(set(ids)):
    raise ValueError("Audit task identity/order changed")
tasks = [json.loads(line) for line in (ROOT / "data/raw/tasks.jsonl").read_text().splitlines()]
if [task["instance_id"] for task in tasks] != ids:
    raise ValueError("Public task identity/order changed")
outcomes = []
for row, task in zip(rows, tasks, strict=True):
    outcome = {"instance_id": row["instance_id"], "repo": row["repo"]}
    for mode in ("gold", "empty"):
        result = row[mode]
        if result["state"] != "finished":
            raise ValueError(f"Unfinished audit: {row['instance_id']} {mode}")
        if result["agent_patch"] != (task["patch"] if mode == "gold" else ""):
            raise ValueError("Audit patch does not match its specified mode")
        outcome[mode] = {key: result[key] for key in ("state", "resolved", "outcome")}
    outcomes.append(outcome)
if sum(row["gold"]["resolved"] for row in outcomes) != summary["gold_pass"]:
    raise ValueError("Gold audit summary mismatch")
if sum(row["empty"]["resolved"] for row in outcomes) != summary["empty_pass"]:
    raise ValueError("Empty audit summary mismatch")
output = EXP / "artifacts/environment_audit_cache"
output.mkdir(parents=True, exist_ok=True)
cache = output / "audit_cache.json"
cache.write_text(
    json.dumps({"manifest": manifest, "summary": summary, "outcomes": outcomes}, indent=2) + "\n"
)
(output / "dataset-metadata.json").write_text(
    json.dumps(
        {
            "id": "kentookumura/gemma4-exp001-environment-audit",
            "title": "Gemma4 exp001 environment audit",
            "licenses": [{"name": "Other"}],
        },
        indent=2,
    )
    + "\n"
)
config_path = EXP / "config.yaml"
config = yaml.safe_load(config_path.read_text())
repair = config["runtime"]["evaluation_environment"]
repair["audit_dir"] = "/kaggle/input/datasets/kentookumura/gemma4-exp001-environment-audit"
repair["audit_sha256"] = hashlib.sha256(cache.read_bytes()).hexdigest()
sources = config["runtime"]["kaggle"]["inference"]["dataset_sources"]
for slug in (
    "kentookumura/gemma4-exp001-evaluation-wheels",
    "kentookumura/gemma4-exp001-environment-audit",
):
    if slug not in sources:
        sources.append(slug)
config_path.write_text(yaml.safe_dump(config, allow_unicode=True, sort_keys=False, width=1000))
print(
    json.dumps(
        {
            "verified_files": len(checksum),
            "cache_sha256": repair["audit_sha256"],
            "summary": summary,
        }
    )
)
