"""Record repair execution provenance without replacing the previous score."""

import argparse
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp001_budget_fit_baseline"
parser = argparse.ArgumentParser()
parser.add_argument("--kind", choices=("audit", "inference", "rescore"), required=True)
parser.add_argument("--version", type=int, required=True)
parser.add_argument("--worker-status", required=True)
parser.add_argument("--output-dir")
parser.add_argument("--error")
args = parser.parse_args()
path = EXP / "metrics.json"
metrics = json.loads(path.read_text())
evidence = metrics.setdefault("evidence", {})
repair = evidence.setdefault("evaluation_environment_repair", {})
runs = repair.setdefault("runs", {})
key = f"{args.kind}_v{args.version}"
entry = runs.setdefault(key, {})
source = EXP / f"exp001_budget_fit_baseline_{args.kind}.py"
entry.update(
    {
        "kind": args.kind,
        "kernel_version": args.version,
        "kernel": f"kentookumura/exp001-budget-fit-baseline-{args.kind}",
        "worker_status": args.worker_status,
        "updated_at": datetime.now(UTC).isoformat(),
        "gpu_enabled": args.kind == "inference",
    }
)
entry.setdefault("source_sha256", hashlib.sha256(source.read_bytes()).hexdigest())
entry.setdefault("config_sha256", hashlib.sha256((EXP / "config.yaml").read_bytes()).hexdigest())
if args.error:
    entry["error"] = args.error
if args.output_dir:
    entry["output_dir"] = args.output_dir
    output = EXP / args.output_dir
    package_source = output / source.name
    if package_source.exists():
        entry["source_sha256"] = hashlib.sha256(package_source.read_bytes()).hexdigest()
    package_config = output / "config.yaml"
    if package_config.exists():
        entry["config_sha256"] = hashlib.sha256(package_config.read_bytes()).hexdigest()
    summary = (
        output
        / "artifacts"
        / ("rescoring_summary.json" if args.kind == "rescore" else "environment_summary.json")
    )
    if summary.exists():
        entry["summary"] = json.loads(summary.read_text())
        entry["summary_sha256"] = hashlib.sha256(summary.read_bytes()).hexdigest()
repair["current_run"] = key
repair["gpu_regeneration_started"] = args.kind == "inference"
if metrics["status"] not in ("usable", "completed", "deprecated", "discarded", "leak-risk"):
    metrics["status"] = (
        "running" if args.worker_status in ("QUEUED", "RUNNING") else "debug_completed"
    )
path.write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n")
print(json.dumps(entry, ensure_ascii=False))
