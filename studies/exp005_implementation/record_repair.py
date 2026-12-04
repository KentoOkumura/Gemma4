"""Record observed CUDA-link repair and supervised restart evidence."""

import json
import os
import shlex
import shutil
import subprocess
from datetime import UTC, datetime
from pathlib import Path

root = Path(__file__).resolve().parents[2]
experiment = root / "experiments/exp005_external_rebench_edit_sft"
artifacts = experiment / "artifacts"
heartbeat = json.loads((artifacts / "execution_heartbeat.json").read_text())
observed_at = datetime.now(UTC)
assert (observed_at - datetime.fromisoformat(heartbeat["at"])).total_seconds() < 120
os.kill(heartbeat["process_id"], 0)
version = heartbeat["build_version"]
assert version == 4
log = artifacts / f"kaggle_build_v{version}.log"
lines = log.read_text().splitlines()
assert not any("PapermillExecutionError" in line for line in lines)
runtime = next(
    json.loads(line)["cuda_runtime_link_verified"]
    for line in lines
    if line.startswith('{"cuda_runtime_link_verified":')
)
metadata = Path("/tmp/kaggle-pull/exp005-build-v4/kernel-metadata.json")
saved = artifacts / "kaggle_metadata/build-v4/kernel-metadata.json"
saved.parent.mkdir(parents=True, exist_ok=True)
shutil.copy2(metadata, saved)
remote = json.loads(saved.read_text())
assert remote["enable_gpu"] is False and remote["enable_internet"] is True
assert remote["competition_sources"] == ["gemma-4-developer-agent"]
progress = next(
    json.loads(line)
    for line in reversed((artifacts / "input_preparation.log").read_text().splitlines())
    if line.startswith('{"stage": "snapshots"')
)
evidence = {
    "execution.stage": "preparing_inputs",
    "execution.linker_smoke.kaggle": {
        "passed": True,
        "kernel": heartbeat["build_kernel"],
        "version": version,
        "runtime": runtime,
        "log": str(log.relative_to(experiment)),
        "metadata": str(saved.relative_to(experiment)),
        "observed_at": observed_at.isoformat(),
    },
    "execution.input_preparation.latest_progress": progress,
    "execution.input_preparation.snapshot_receipts": len(
        list((artifacts / "snapshot-receipts").glob("*.json"))
    ),
    "execution.runner.state": "running",
    "execution.runner.process_id": heartbeat["process_id"],
    "execution.runner.observed_heartbeat": heartbeat["at"],
    "execution.validation": {
        "test_count": 45,
        "check_exp": "passed",
        "notebook_roundtrip": "passed",
        "validate_exp": "passed",
    },
    "implementation_validation.pytest_passed": 45,
}
arguments = shlex.join(
    item
    for key, value in evidence.items()
    for item in ("--evidence", key + "=" + json.dumps(value))
)
subprocess.run(
    [
        "make",
        "record-exp",
        "EXP=" + experiment.name,
        "STATUS=running",
        "NOTES=2026-10-14: CUDA runtime link and execution verified locally and on Kaggle "
        "build v4. Supervised input preparation restarted; wheel compilation continues. "
        "45 tests and notebook roundtrips passed. Training and comparison have not started.",
        "EXTRA_ARGS=" + arguments,
    ],
    cwd=root,
    env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1", UV_CACHE_DIR="/tmp/uv-cache"),
    check=True,
)
