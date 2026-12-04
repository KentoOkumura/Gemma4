"""Read the exact data v2 state and save a bounded output inventory."""

import json
from datetime import UTC, datetime
from pathlib import Path

from inspect_output_inventory import inspect

artifacts = Path("experiments/exp005_external_rebench_edit_sft/artifacts")
row = inspect({
    "kind": "data",
    "kernel": "kentookumura/exp005-external-rebench-edit-sft-data",
    "version": 2,
})
assert row["latest_version"] == 2, row
report = {"at": datetime.now(UTC).isoformat(), "observation": row}
output = artifacts / "data_v2_retry_observation_20261020.json"
output.write_text(json.dumps(report, indent=2) + "\n")
print(json.dumps({
    "at": report["at"],
    "latest_version": row["latest_version"],
    "version_status": row.get("version_status"),
    "listed_files": len(row.get("output_inventory", {}).get("files", [])),
    "evidence": str(output),
}, indent=2))
