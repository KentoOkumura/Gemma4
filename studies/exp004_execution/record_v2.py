"""Record the two authorized Kaggle launches without treating them as results."""

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp004_budget_control_local_edit"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


metrics_path = EXP / "metrics.json"
metrics = json.loads(metrics_path.read_text())
observed = datetime.now(UTC).isoformat()
for name, id_no in (("control", 138611642), ("inference", 138611789)):
    kernel_id = f"kentookumura/exp004-budget-control-local-edit-{name}"
    pulled = Path(f"/tmp/kaggle-pull/exp004-{name}-v2")
    package = EXP / "kaggle" / name
    metadata = json.loads((pulled / "kernel-metadata.json").read_text())
    local_metadata = json.loads((package / "kernel-metadata.json").read_text())
    remote_source = next(pulled.glob("*.ipynb"))
    local_source = package / local_metadata["code_file"]
    remote = json.loads(remote_source.read_text())
    local = json.loads(local_source.read_text())
    remote_cells = [(c["cell_type"], "".join(c["source"])) for c in remote["cells"]]
    local_cells = [(c["cell_type"], "".join(c["source"])) for c in local["cells"]]
    assert remote_cells == local_cells, f"Kaggle source differs for {name}"
    assert metadata["id"] == kernel_id
    assert metadata["enable_gpu"] is True
    assert metadata["enable_internet"] is False
    assert metadata["is_private"] is True
    assert metadata["competition_sources"] == ["gemma-4-developer-agent"]
    evidence_dir = EXP / "artifacts/deployment" / f"{name}_v2"
    evidence_dir.mkdir(parents=True, exist_ok=True)
    for path in (remote_source, pulled / "kernel-metadata.json"):
        (evidence_dir / path.name).write_bytes(path.read_bytes())
    log_path = Path(f"/tmp/exp004-{name}-v2-live.log")
    gpu_observations = []
    for line in log_path.read_text().splitlines():
        if line.startswith('{"gpus":'):
            gpu_observations.append(json.loads(line)["gpus"])
    assert gpu_observations and len(gpu_observations[-1]) == 4
    atomic_observations = {
        "observed_at": observed,
        "gpus": gpu_observations[-1],
        "dependency_installation_observed": True,
        "official_compile_observed": False,
        "task_generation_observed": False,
    }
    (evidence_dir / "startup_observations.json").write_text(
        json.dumps(atomic_observations, indent=2) + "\n"
    )
    metrics["evidence"]["execution_runs"][f"{name}_v2"] = {
        "kernel_id": kernel_id,
        "kernel_version": 2,
        "kernel_id_no": id_no,
        "url": f"https://www.kaggle.com/code/{kernel_id}",
        "worker_status": "RUNNING",
        "observed_at": observed,
        "resource": "NvidiaL4",
        "internet_enabled": False,
        "gpu_count": 4,
        "gpus": gpu_observations[-1],
        "dependency_installation_observed": True,
        "official_compile_observed": False,
        "task_generation_observed": False,
        "pulled_source_cells_match": True,
        "package_notebook_sha256": sha(local_source),
        "pulled_notebook_sha256": sha(remote_source),
        "package_metadata_sha256": sha(package / "kernel-metadata.json"),
        "config_sha256": sha(EXP / "config.yaml"),
        "deployment_evidence": str(evidence_dir.relative_to(EXP)),
        "notebook_runtime_seconds": None,
        "performance_result": False,
    }
implementation = metrics["evidence"]["implementation"]
for relative in implementation["source_sha256"]:
    implementation["source_sha256"][relative] = sha(EXP / relative)
implementation["verified_at"] = observed
metrics_path.write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n")
print("Verified both deployed sources and recorded version 2 launches.")
