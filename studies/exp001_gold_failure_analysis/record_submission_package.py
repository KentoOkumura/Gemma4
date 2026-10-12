"""Verify and record the CPU notebook that packages the unchanged baseline ZIP."""

import argparse
import hashlib
import json
import zipfile
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp001_budget_fit_baseline"
parser = argparse.ArgumentParser()
parser.add_argument("--version", type=int, required=True)
parser.add_argument("--worker-status", required=True)
parser.add_argument("--output-dir")
args = parser.parse_args()
source_name = "exp001_budget_fit_baseline_submission.py"
metrics_path = EXP / "metrics.json"
metrics = json.loads(metrics_path.read_text())
evidence = metrics.setdefault("evidence", {}).setdefault("submission_packaging", {})
run = evidence.setdefault("runs", {}).setdefault(str(args.version), {})


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


run.setdefault("source_sha256", sha(EXP / source_name))
run.setdefault("config_sha256", sha(EXP / "config.yaml"))
run.update(
    {
        "kernel": "kentookumura/exp001-budget-fit-baseline-submission",
        "kernel_version": args.version,
        "worker_status": args.worker_status,
        "gpu_enabled": False,
        "updated_at": datetime.now(UTC).isoformat(),
    }
)
if args.output_dir:
    output = EXP / args.output_dir
    manifest_path = output / "artifacts/submission_manifest.json"
    manifest = json.loads(manifest_path.read_text())
    for path, field in (
        (output / source_name, "source_sha256"),
        (output / "config.yaml", "config_sha256"),
    ):
        if sha(path) != manifest[field] or manifest[field] != run[field]:
            raise ValueError(f"Executed {field} differs from pushed content")
    original = EXP / "artifacts/kaggle_v2/submission.zip"
    root_zip = output / "submission.zip"
    if sha(root_zip) != sha(original) or sha(root_zip) != manifest["submission_sha256"]:
        raise ValueError("Kaggle root ZIP differs from the verified baseline")
    if sha(output / "artifacts/submission.zip") != sha(root_zip):
        raise ValueError("Kaggle artifact ZIP differs from root ZIP")
    with zipfile.ZipFile(root_zip) as archive:
        if archive.testzip() is not None:
            raise ValueError("Kaggle ZIP CRC verification failed")
        actual = {
            name: hashlib.sha256(archive.read(name)).hexdigest() for name in archive.namelist()
        }
    if actual != manifest["file_sha256"] or len(actual) != 4:
        raise ValueError("Kaggle ZIP file contents changed")
    if (
        not manifest["execution_finished"]
        or manifest["model_generation_run"]
        or manifest["task_evaluation_run"]
    ):
        raise ValueError("Packaging did not finish or unexpectedly generated/evaluated tasks")
    run.update(
        {
            "output_dir": args.output_dir,
            "manifest": manifest,
            "manifest_sha256": sha(manifest_path),
            "submission_sha256": sha(root_zip),
            "zip_matches_original": True,
            "verified_agent_files": len(actual),
            "packaging_elapsed_seconds": manifest["notebook_runtime_seconds"],
            "notebook_runtime_seconds": None,
            "raw_manifest_timing_scope": (
                "The raw manifest runtime starts after imports/bootstrap; "
                "it measures ZIP packaging, not the entire notebook execution."
            ),
        }
    )
evidence["current_kernel_version"] = args.version
if metrics["status"] not in ("usable", "completed", "deprecated", "discarded", "leak-risk"):
    metrics["status"] = (
        "running" if args.worker_status in ("RUNNING", "QUEUED") else "debug_completed"
    )
metrics["updated_at"] = datetime.now(UTC).isoformat()
metrics_path.write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n")
print(json.dumps(run, ensure_ascii=False))
