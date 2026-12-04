"""Read only the manifest and verification receipt of the completed Kaggle copy."""

import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp005_external_rebench_edit_sft"
sys.path.insert(0, str(EXP))
from kaggle_outputs import download_artifacts  # noqa: E402
from run_execution import record, save, verify_checkpoint_receipt  # noqa: E402

config = yaml.safe_load((EXP / "config.yaml").read_text())
kind = "deps_saved_004"
kernel = "kentookumura/exp005-external-rebench-edit-sft-deps-saved-004"
expected = config["external_data"]["checkpoint_copies"][kind]["manifest_sha256"]
output = EXP / "artifacts/kaggle_outputs/deps_saved_004-v1"
selected = ["artifacts/checkpoint/input_manifest.json", "artifacts/checkpoint/verification.json"]
download_artifacts(kernel, output, required_files=selected, selected_files=selected)
checkpoint = output / "artifacts/checkpoint"
verify_checkpoint_receipt(checkpoint, expected)
manifest = json.loads((checkpoint / "input_manifest.json").read_text())
receipt = json.loads((checkpoint / "verification.json").read_text())
save(EXP / "artifacts/kaggle_metadata/deps_saved_004-v1-verification.json", receipt)
evidence = {
    "at": datetime.now(UTC).isoformat(), "kernel": kernel, "version": 1,
    "manifest_sha256": expected, "verified_files": receipt["verified_files"],
    "processed_issues": manifest["processed_issues"], "total_issues": manifest["total_issues"],
    "local_downloaded_bytes": sum((output / name).stat().st_size for name in selected),
}
record({
    "execution.jobs.deps_saved_004.1.outcome": "complete",
    "execution.jobs.deps_saved_004.1.verification": evidence,
    "execution.dependency_preparation.state": "checkpoint_verified_ready_to_resume",
})
print(json.dumps(evidence), flush=True)
