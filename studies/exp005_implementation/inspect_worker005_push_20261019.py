"""Inspect whether the failed worker005 push created a remote version."""
import json
from datetime import UTC, datetime
from pathlib import Path

from inspect_output_inventory import inspect

job = {
    "kind": "deps_worker_005",
    "kernel": "kentookumura/exp005-external-rebench-edit-sft-deps-worker-005",
    "version": 17,
}
report = {"checked_at_utc": datetime.now(UTC).isoformat(), "observation": inspect(job)}
output = Path("experiments/exp005_external_rebench_edit_sft/artifacts/worker005_push_failure_probe_20261019.json")
output.write_text(json.dumps(report, indent=2) + "\n")
print(json.dumps(report, indent=2))
