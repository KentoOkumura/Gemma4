"""Inspect exact-version data progress without mutating or restarting Kaggle jobs."""

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

from inspect_output_inventory import inspect

EXP = Path("experiments/exp005_external_rebench_edit_sft")
A = EXP / "artifacts"
LOG = A / "kaggle_data_v3_diagnosis_20261020T0723.log"
previous = A / "kaggle_data_v3_followup.log"
metrics = json.loads((EXP / "metrics.json").read_text())
state = json.loads((A / "teacher_preparation_state.json").read_text())
assert state["data"]["version"] == 3
remote = inspect({
    "kind": "data",
    "kernel": state["data"]["metadata"]["id"],
    "version": 3,
})
assert remote["latest_version"] == 3
text = LOG.read_text(errors="replace")
prior = previous.read_text(errors="replace")
local = json.loads((A / "data_v3_process_inspection_20261020T0723.json").read_text())
plan = json.loads((A / "dependency_consolidation_plan.json").read_text())
report = {
    "checked_at": datetime.now(UTC).isoformat(),
    "remote": remote,
    "started_at": metrics["evidence"]["execution"]["jobs"]["data"]["3"]["at"],
    "local_controller": {
        key: local[key]
        for key in ("runner", "process_alive", "children", "locks", "phase", "verified_groups")
    },
    "latest_log": {
        "path": str(LOG.resolve()),
        "bytes": LOG.stat().st_size,
        "sha256": hashlib.sha256(LOG.read_bytes()).hexdigest(),
        "tail": text.splitlines()[-6:],
        "official_wheels_verified": '"verified_files": 41' in text,
        "pip_installation_completed": "Successfully installed adk-eval-core" in text,
        "source_metadata_verified": '"dependency_source_metadata_verified": true' in text,
        "split_counts_present": '"split_counts"' in text,
        "teacher_counts_present": '"processed_issues"' in text,
        "traceback_present": "Traceback (most recent call last)" in text,
    },
    "prior_log": {
        "path": str(previous.resolve()),
        "bytes": previous.stat().st_size,
        "pip_installation_completed": "Successfully installed adk-eval-core" in prior,
    },
    "consolidation_plan_summary": {
        key: value
        for key, value in plan.items()
        if not isinstance(value, (dict, list))
    },
    "interpretation": {
        "confirmed_progress_since_previous_check": "pip installation completed",
        "current_compute_progress": "unconfirmed after pip; no intermediate input verification logs",
        "compute_stopped": "not established",
        "controller_exit": "expected: one-shot launch completed",
        "recurring_monitor": "PAUSED",
        "jobs_changed": False,
    },
}
output = A / "data_v3_quiet_log_diagnosis_20261020.json"
output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
print(json.dumps(report, ensure_ascii=False, indent=2))
