"""Record CPU rescore provenance separately from the original generation score."""

from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path

import yaml
from prepare_saved_patches import sha

EXP = Path(__file__).resolve().parent


def record(version, worker_status, output_dir=None):
    path = EXP / "metrics.json"
    metrics = json.loads(path.read_text())
    evidence = metrics["evidence"].setdefault("saved_patch_rescoring", {})
    run = evidence.setdefault("runs", {}).setdefault(f"rescore_v{version}", {})
    package = EXP / "kaggle/rescore"
    run.setdefault("source_sha256", sha(package / f"{EXP.name}_rescore.py"))
    run.setdefault("config_sha256", sha(package / "config.yaml"))
    config = yaml.safe_load((package / "config.yaml").read_text())
    run.update(
        kernel_id="kentookumura/exp002-issue-reproduction-verification-rescore",
        kernel_version=version,
        worker_status=worker_status,
        observed_at=datetime.now(UTC).isoformat(),
        resource="CPU",
        internet_enabled=False,
        model_generation_run=False,
        original_generation_kernel_version=4,
        patch_input_sha256=config["runtime"]["rescore"]["saved_patch_rescoring"]["input_sha256"],
        audit_cache_sha256=config["runtime"]["rescore"]["evaluation_environment"]["audit_sha256"],
        parent_kernel_version=1,
        execution_state=(
            "running"
            if worker_status in ("QUEUED", "RUNNING")
            else "finished"
            if worker_status == "COMPLETE"
            else "failed"
        ),
    )
    if output_dir:
        root = EXP / output_dir
        run["output_dir"] = output_dir
        summary_path = root / "artifacts/rescoring_summary.json"
        if summary_path.exists():
            run["summary"] = json.loads(summary_path.read_text())
            run["summary_sha256"] = sha(summary_path)
            run["notebook_runtime_seconds"] = run["summary"]["notebook_runtime_seconds"]
        if sha(root / f"{EXP.name}_rescore.py") != run["source_sha256"]:
            raise ValueError("Downloaded execution source differs from pushed source")
        if sha(root / "config.yaml") != run["config_sha256"]:
            raise ValueError("Downloaded execution config differs from pushed config")
    evidence["current_run"] = f"rescore_v{version}"
    evidence["fresh_generation_performance_measured"] = False
    if metrics["status"] not in ("usable", "completed", "deprecated", "discarded", "leak-risk"):
        metrics["status"] = (
            "running"
            if run["execution_state"] == "running"
            else "failed"
            if run["execution_state"] == "failed"
            else "debug_completed"
        )
    path.write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(run, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", required=True, type=int)
    parser.add_argument("--worker-status", required=True)
    parser.add_argument("--output-dir")
    args = parser.parse_args()
    record(args.version, args.worker_status, args.output_dir)
