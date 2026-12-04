"""Inspect worker003 v26 after a status timeout; only bounded read-only API calls."""

import json
from datetime import UTC, datetime
from pathlib import Path

from inspect_output_inventory import inspect

root = Path(__file__).resolve().parents[2]
artifacts = root / "experiments/exp005_external_rebench_edit_sft/artifacts"
job = {
    "kind": "deps_worker_003",
    "kernel": "kentookumura/exp005-external-rebench-edit-sft-deps-worker-003",
    "version": 26,
}
report = {"checked_at_utc": datetime.now(UTC).isoformat(), "observations": [inspect(job)]}
path = artifacts / "worker003_v26_inventory_20261019T0205.json"
path.write_text(json.dumps(report, indent=2) + "\n")
print(json.dumps(report, indent=2))
