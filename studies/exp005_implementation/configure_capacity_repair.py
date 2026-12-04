"""Keep the experiment contract while bounding dependency storage and monitoring."""

import json
import sys
from pathlib import Path

import yaml

root = Path(__file__).resolve().parents[2]
experiment = root / "experiments/exp005_external_rebench_edit_sft"
path = experiment / "config.yaml"
config = yaml.safe_load(path.read_text())
config["external_data"].update(
    dependency_command_cache_dir="/tmp/exp005-dependency-cache",
    dependency_min_disk_free_bytes=2 * 1024**3,
    dependency_start_min_free_bytes=8 * 1024**3,
    dependency_part_max_bytes=2 * 1024**3,
    dependency_capacity_poll_seconds=2,
    dependency_output_storage="kernel",
)
config["runtime"]["kaggle_log_retry_seconds"] = 30
path.write_text(yaml.safe_dump(config, allow_unicode=True, sort_keys=False))
sys.path.insert(0, str(experiment))
from run_execution import record  # noqa: E402

events = []
for line in (experiment / "artifacts/kaggle_dependencies_failure_check.log").read_text().splitlines():
    try:
        events.append(json.loads(line))
    except json.JSONDecodeError:
        pass
tasks = [event for event in events if event.get("stage") == "task_dependencies"]
record({
    "execution.jobs.dependencies.3.outcome": "failed",
    "execution.jobs.dependencies.3.failure": "Kaggle disk full; log monitor had previously disconnected",
    "execution.jobs.dependencies.3.processed_issues_observed": len(tasks),
    "execution.jobs.dependencies.3.ready_issues_observed": sum(bool(task["ready"]) for task in tasks),
    "execution.jobs.dependencies.3.artifacts_recovered": False,
    "execution.jobs.dependencies.3.failure_log": "artifacts/kaggle_dependencies_failure_check.log",
    "execution.dependency_preparation.state": "repairing_disk_capacity_and_log_monitor",
}, status="failed")
