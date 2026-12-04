"""Read the exact data v3 state and save its bounded output and log evidence."""

import hashlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

from inspect_output_inventory import inspect

artifacts = Path("experiments/exp005_external_rebench_edit_sft/artifacts")
row = inspect({
    "kind": "data",
    "kernel": "kentookumura/exp005-external-rebench-edit-sft-data",
    "version": 3,
})
assert row["latest_version"] == 3, row
log = Path(sys.argv[1]) if len(sys.argv) > 1 else artifacts / "kaggle_data_v3.log"
raw = log.read_bytes() if log.exists() else b""
lines = raw.decode(errors="replace").splitlines()
markers = (
    "locating_official_wheels",
    "official_wheel_manifest_resolved",
    "official_wheels_verified",
    "Traceback",
    "Error",
    "processed_issues",
    "teacher_examples",
)
log_observation = {
    "path": str(log.resolve()),
    "bytes": len(raw),
    "sha256": hashlib.sha256(raw).hexdigest(),
    "markers": [line for line in lines if any(marker in line for marker in markers)][-30:],
    "tail": lines[-20:],
}
report = {
    "at": datetime.now(UTC).isoformat(),
    "observation": row,
    "log_observation": log_observation,
}
output = artifacts / "data_v3_retry_observation_20261020.json"
output.write_text(json.dumps(report, indent=2) + "\n")
print(json.dumps({
    "at": report["at"],
    "latest_version": row["latest_version"],
    "version_status": row.get("version_status"),
    "listed_files": len(row.get("output_inventory", {}).get("files", [])),
    "evidence": str(output),
    "log_observation": log_observation,
}, indent=2))
