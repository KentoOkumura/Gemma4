"""Read a compact progress snapshot without interrupting the active experiment."""

import argparse
import json
import os
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

root = Path(__file__).resolve().parents[2]
experiment = root / "experiments/exp005_external_rebench_edit_sft"
artifacts = experiment / "artifacts"
inputs = artifacts / "external_inputs"
heartbeat = json.loads((artifacts / "execution_heartbeat.json").read_text())
observed_at = datetime.now(UTC)
os.kill(heartbeat["process_id"], 0)


def last_progress(path, stage):
    for line in reversed(path.read_text().splitlines()):
        if line.startswith('{"stage": "' + stage + '"'):
            return json.loads(line)
    return None


receipts = [
    json.loads(path.read_text()) for path in (inputs / "dependency_receipts").glob("*.json")
]
failures = Counter(row.get("reason", "unknown") for row in receipts if not row["ready"])
manifest = inputs / "input_manifest.json"
snapshot = {
    "observed_at": observed_at.isoformat(),
    "heartbeat": heartbeat,
    "heartbeat_age_seconds": (
        observed_at - datetime.fromisoformat(heartbeat["at"])
    ).total_seconds(),
    "snapshot_progress": last_progress(artifacts / "input_preparation.log", "snapshots"),
    "dependency_progress": last_progress(
        artifacts / "dependency_preparation.log", "task_dependencies"
    ),
    "dependency_receipts": {
        "processed": len(receipts),
        "ready": sum(row["ready"] for row in receipts),
        "failed": sum(not row["ready"] for row in receipts),
        "failure_reasons": dict(failures),
    },
    "source_manifest_exists": manifest.is_file(),
    "dependency_preparation_finished": json.loads(manifest.read_text()).get(
        "dependency_preparation_finished", False
    ),
    "corpus_exists": (artifacts / "corpus/input_manifest.json").is_file(),
    "adapter_exists": (artifacts / "training/adapter_manifest.json").is_file(),
    "comparison_exists": (artifacts / "comparison/paired_results.json").is_file(),
}
print(json.dumps(snapshot, ensure_ascii=False, indent=2))

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--record", action="store_true")
if parser.parse_args().record:
    sys.path.insert(0, str(experiment))
    from run_execution import record, save

    save(artifacts / "status_snapshot.json", snapshot)
    record(
        {
            "execution.stage": "preparing_task_dependencies",
            "execution.input_preparation.state": "preparing_dependencies",
            "execution.input_preparation.inspected": snapshot["snapshot_progress"]["completed"],
            "execution.input_preparation.snapshot_receipts": len(
                list((artifacts / "snapshot-receipts").glob("*.json"))
            ),
            "execution.input_preparation.source_acquisition": snapshot["snapshot_progress"],
            "execution.input_preparation.latest_progress": snapshot["dependency_progress"],
            "execution.input_preparation.task_dependencies": {
                key: value
                for key, value in snapshot["dependency_receipts"].items()
                if key != "failure_reasons"
            },
            "execution.input_preparation.dependency_total": snapshot["dependency_progress"][
                "total"
            ],
            "execution.input_preparation.observed_at": snapshot["observed_at"],
            "execution.runner.observed_heartbeat": heartbeat["at"],
            "execution.status_snapshot": "artifacts/status_snapshot.json",
        },
        status="running",
    )
