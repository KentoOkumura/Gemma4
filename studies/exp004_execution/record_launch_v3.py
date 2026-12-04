"""Verify the pulled v3 candidate and record observed startup evidence."""

import hashlib
import json
import re
from datetime import UTC, datetime
from pathlib import Path

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
PULLED = Path("/tmp/kaggle-pull/exp004-inference-v3")
PACKAGE = EXP / "kaggle/inference"
DEST = EXP / "artifacts/deployment/inference_v3"
kernel_id = "kentookumura/exp004-budget-control-local-edit-inference"
metadata = json.loads((PULLED / "kernel-metadata.json").read_text())
local_metadata = json.loads((PACKAGE / "kernel-metadata.json").read_text())
remote_source = PULLED / metadata["code_file"]
local_source = PACKAGE / local_metadata["code_file"]
cells = lambda path: [
    (cell["cell_type"], "".join(cell["source"]))
    for cell in json.loads(path.read_text())["cells"]
]
assert cells(remote_source) == cells(local_source), "Deployed cell sources differ"
for key in ("id", "enable_gpu", "enable_internet", "is_private", "competition_sources", "machine_shape", "model_sources", "docker_image"):
    assert metadata[key] == local_metadata[key], key
assert metadata["id_no"] == 138611789
assert metadata["machine_shape"] == "NvidiaL4"
assert local_metadata["run_on_push"] is True
assert set(metadata["dataset_sources"]) == {
    "kentookumura/exp002-gemma4-wheelhouse-v29",
    "kentookumura/gemma4-exp001-evaluation-wheels",
    "kentookumura/gemma4-exp001-environment-audit",
}
log = Path("/tmp/exp004-inference-v3-live.log").read_text()
gpu_observations = [json.loads(line)["gpus"] for line in log.splitlines() if line.startswith('{"gpus":')]
assert gpu_observations and len(gpu_observations[-1]) == 4
assert all(gpu["name"] == "NVIDIA L4" for gpu in gpu_observations[-1])
started = list(dict.fromkeys(re.findall(r"\[\d+/129\] budget_control_local_edit: (\S+)", log)))
observed = datetime.now(UTC).isoformat()
observations = {
    "observed_at": observed,
    "gpus": gpu_observations[-1],
    "dependency_installation_observed": "Successfully installed adk-eval-core" in log,
    "official_compile_observed": bool(started),
    "task_generation_observed": bool(started),
    "started_task_ids": started,
}
DEST.mkdir(parents=True, exist_ok=True)
for path in (remote_source, PULLED / "kernel-metadata.json", EXP / "config.yaml"):
    (DEST / path.name).write_bytes(path.read_bytes())
(DEST / "startup_observations.json").write_text(json.dumps(observations, indent=2) + "\n")
metrics_path = EXP / "metrics.json"
metrics = json.loads(metrics_path.read_text())
sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
run = metrics["evidence"]["execution_runs"].setdefault("inference_v3", {})
run.update({
    "kernel_id": kernel_id,
    "kernel_version": 3,
    "generation_revision": "v3",
    "kernel_id_no": metadata["id_no"],
    "url": f"https://www.kaggle.com/code/{kernel_id}",
    "push_observed_at": "2026-10-20T10:22:51+00:00",
    "worker_status": "RUNNING",
    "status_evidence": "CLI kernels status returned RUNNING after push and before this startup snapshot",
    "resource": metadata["machine_shape"],
    "internet_enabled": False,
    "gpu_count": 4,
    **observations,
    "pulled_source_cells_match": True,
    "package_notebook_sha256": sha(local_source),
    "pulled_notebook_sha256": sha(remote_source),
    "package_metadata_sha256": sha(PACKAGE / "kernel-metadata.json"),
    "source_sha256": sha(EXP / f"{EXP.name}_inference.py"),
    "config_sha256": sha(EXP / "config.yaml"),
    "candidate_submission_sha256": metrics["evidence"]["implementation"]["agent_packages"]["budget_control_local_edit"]["submission_sha256"],
    "deployment_evidence": str(DEST.relative_to(EXP)),
    "notebook_runtime_seconds": None,
    "performance_result": False,
})
metrics["evidence"]["kaggle"].update({
    "kernel_id": kernel_id,
    "kernel_version": 3,
    "url": run["url"],
    "resource": metadata["machine_shape"],
    "internet_enabled": False,
    "gpus": observations["gpus"],
})
metrics["evidence"]["execution_resource_before_v3"]["run_on_push_prepared"] = True
metrics["evidence"]["call_interface_repair"].update(
    model_generation_started=bool(started), official_compile_checked=bool(started),
)
if started:
    metrics["evidence"]["implementation"]["official_compile_checked"] = True
metrics_path.write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n")
print(json.dumps({"deployed_cells_match": True, **observations}, indent=2))
