"""One bounded retry of an unaccepted worker005 push, retaining its error body."""

import importlib
import json
import re
import subprocess
from datetime import UTC, datetime
from types import SimpleNamespace

import requests
from kaggle.api.kaggle_api_extended import KaggleApi
from retry_w1_009_checkpoint import confirm_remote, execution, experiment

parallel = importlib.import_module("parallel_dependencies")
marker = execution.ARTIFACTS / "worker005_push_diagnosis_20261018.json"
if marker.exists():
    raise RuntimeError("Push diagnosis already attempted; inspect saved result")
api = KaggleApi()
api.authenticate()
original_make = execution.make
report = {"at_utc": datetime.now(UTC).isoformat(), "kind": "deps_worker_005"}


def diagnostic_make(target, *arguments):
    if target != "push-kaggle-notebook":
        return original_make(target, *arguments)
    package = experiment / "kaggle/deps_worker_005"
    try:
        response = api.kernels_push(str(package))
    except requests.HTTPError as error:
        report["http_status"] = error.response.status_code
        report["error_body"] = re.sub(
            r"https?://[^\s\"<>]+", "[URL omitted]", error.response.text[:5000]
        )
        execution.save(marker, report)
        raise RuntimeError("Kaggle push rejected; see the bounded diagnostic receipt") from None
    report["response"] = response.to_dict()
    execution.save(marker, report)
    if response.error:
        raise RuntimeError("Kaggle push returned an error; see diagnostic receipt")
    return SimpleNamespace(stdout=f"Kernel version {response.versionNumber} successfully pushed.")


with execution.execution_lock(execution.ARTIFACTS / "execution.lock"):
    path = execution.ARTIFACTS / "dependency_parallel_state.json"
    state = json.loads(path.read_text())
    worker = state["workers"]["deps_worker_005"]
    if worker["phase"] != "idle" or worker["version"] != 6 or 6 not in worker["consumed_versions"]:
        raise RuntimeError("Worker changed; refusing duplicate push")
    confirm_remote(api, worker["metadata"]["id"], 6, {"COMPLETE", "COMPLETED"})
    execution.save(marker, report)
    execution.make = diagnostic_make
    metadata, version = execution.start_notebook("deps_worker_005")
    worker.update(metadata=metadata, version=version, phase="running")
    parallel.save_state(state)
    execution.record(
        {
            "execution.worker005_push_diagnosis_20261018": report,
            "execution.stop_reason": None,
            "execution.runner.state": "restarting",
        },
        status="running",
    )
subprocess.run(
    ["uv", "run", "python", str(experiment / "run_execution.py"), "--detach"],
    cwd=execution.ROOT,
    env=execution.ENV,
    check=True,
)
print(json.dumps(report, indent=2))
