"""Prepare the two unobservable sessions for review; never push or cancel jobs."""

import copy
import hashlib
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import yaml

experiment = Path(__file__).resolve().parents[2] / "experiments/exp005_external_rebench_edit_sft"
sys.path.insert(0, str(experiment))
from kaggle_checkpoints import configure_checkpoint_notebook  # noqa: E402

config = yaml.safe_load((experiment / "config.yaml").read_text())
original = copy.deepcopy(config)
kind = "deps_saved_w1_002"
specification = config["external_data"]["checkpoint_copies"][kind]
source_manifest = (
    experiment
    / "artifacts/kaggle_outputs/deps_worker_001-v2/artifacts/task_dependencies/input_manifest.json"
)
manifest_sha = hashlib.sha256(source_manifest.read_bytes()).hexdigest()
if manifest_sha != specification["manifest_sha256"]:
    raise RuntimeError("The source checkpoint identity changed")
configure_checkpoint_notebook(
    experiment,
    config,
    specification["source_kernel"],
    2,
    manifest_sha,
    kind=kind,
)
if config != original:
    raise RuntimeError("Preparing progress output unexpectedly changed the configuration")

parallel = json.loads((experiment / "artifacts/dependency_parallel_state.json").read_text())
worker = parallel["workers"]["deps_worker_002"]
if worker["version"] != 2 or worker["processed_issues"] != 36:
    raise RuntimeError("Worker002 has changed since the progress investigation")
plan = {
    "prepared_at_utc": datetime.now(UTC).isoformat(),
    "requires_explicit_cancel_approval": True,
    "remote_actions_performed": False,
    "retry_limit": 1,
    "targets": {
        kind: {
            "current_version": 1,
            "source_kernel": specification["source_kernel"],
            "source_version": 2,
            "source_manifest_sha256": manifest_sha,
            "source_processed_issues": json.loads(source_manifest.read_text())["processed_issues"],
            "change": "Print checkpoint start and verified/copied file counts",
        },
        "deps_worker_002": {
            "current_version": 2,
            "partition": worker["partition"],
            "last_saved_kernel": worker["last_saved_kernel"],
            "saved_processed_issues": worker["processed_issues"],
            "saved_manifest_sha256": worker["last_manifest_sha256"],
            "preparation_source_sha256": config["external_data"][
                "dependency_preparation_source_sha256"
            ],
            "change": "Resume the same partition from verified saved checkpoints",
        },
    },
}
path = experiment / "artifacts/notebook_progress_recovery_plan.json"
path.write_text(json.dumps(plan, indent=2) + "\n")
print(json.dumps(plan, indent=2))
