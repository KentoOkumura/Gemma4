"""Reload only the local controller and request a switch after remote preservation."""

from __future__ import annotations

import argparse
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

root = Path(__file__).resolve().parents[2]
experiment = root / "experiments/exp005_external_rebench_edit_sft"
sys.path.insert(0, str(experiment))
import run_execution as execution  # noqa: E402

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--controller-pid", type=int, required=True)
arguments = parser.parse_args()
request_id = "five-workers-20261017"
current = execution.config()["external_data"].get("dependency_repartition_request")
if current:
    raise SystemExit("Transition already requested; inspect it instead of restarting again.")
pid = arguments.controller_pid
heartbeat = json.loads((execution.ARTIFACTS / "execution_heartbeat.json").read_text())
command_line = Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")
if (
    heartbeat["process_id"] != pid
    or str(experiment / "run_execution.py").encode() not in command_line
):
    raise SystemExit("Controller identity does not match the current heartbeat.")
locks = subprocess.run(
    ["lslocks", "--pid", str(pid), "--noheadings", "--output", "PATH"],
    capture_output=True,
    text=True,
    check=True,
).stdout.splitlines()
if str(execution.ARTIFACTS / "execution.lock") not in [line.strip() for line in locks]:
    raise SystemExit("The specified controller does not own the execution lock.")
before = json.loads((execution.ARTIFACTS / "dependency_parallel_state.json").read_text())
for index in range(5):
    if not (experiment / f"{experiment.name}_deps_worker_{index + 1:03d}.ipynb").exists():
        raise SystemExit("A tested continuation notebook is missing.")
# This signal targets the local Python controller, never a Kaggle session.
os.kill(pid, signal.SIGTERM)
for _ in range(100):
    if not Path(f"/proc/{pid}").exists():
        break
    time.sleep(0.2)
else:
    raise SystemExit("Controller did not exit; no second controller was started.")
with execution.execution_lock(execution.ARTIFACTS / "execution.lock"):
    value = execution.config()
    value["external_data"]["dependency_repartition_request"] = {
        "id": request_id,
        "target_workers": 5,
        "phase": "requested",
        "authorization": "User approved five workers after preservation; no remote cancellation.",
    }
    execution.write_config(value)
    execution.save(
        execution.ARTIFACTS / "five_worker_transition_deployment.json",
        {
            "previous_controller_pid": pid,
            "request": value["external_data"]["dependency_repartition_request"],
            "previous_workers": before["workers"],
            "kaggle_cancel_called": False,
        },
    )
    execution.command(["make", "validate-exp", "EXP=" + experiment.name])
subprocess.run(
    ["uv", "run", "python", str(experiment / "run_execution.py"), "--detach"],
    cwd=root,
    env=execution.ENV,
    check=True,
)
