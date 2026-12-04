"""Inspect current w6 checkpoint metadata without downloading output bodies."""
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

from inspect_output_inventory import inspect

jobs = [
    {
        "kind": "deps_saved_w6_012",
        "kernel": "kentookumura/exp005-external-rebench-edit-sft-deps-saved-w6-012",
        "version": 1,
    },
    {
        "kind": "deps_worker_005",
        "kernel": "kentookumura/exp005-external-rebench-edit-sft-deps-worker-005",
        "version": 16,
    },
]
with ThreadPoolExecutor(max_workers=2) as pool:
    rows = list(pool.map(inspect, jobs))
report = {"checked_at_utc": datetime.now(UTC).isoformat(), "observations": rows}
output = Path("experiments/exp005_external_rebench_edit_sft/artifacts/output_inventory_20261018T1405.json")
output.write_text(json.dumps(report, indent=2) + "\n")
print(json.dumps(report, indent=2))
