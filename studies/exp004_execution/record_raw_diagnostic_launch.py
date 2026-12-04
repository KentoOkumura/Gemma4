"""Verify deployed v4 cells and retain the one-task diagnostic contract."""

import hashlib
import json
import zipfile
from datetime import UTC, datetime
from pathlib import Path

from kaggle import api

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
PULLED = Path("/tmp/kaggle-pull/exp004-inference-v4")
PACKAGE = EXP / "kaggle/inference"
DEST = EXP / "artifacts/deployment/inference_v4"
KERNEL = "kentookumura/exp004-budget-control-local-edit-inference"
sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
local = json.loads((PACKAGE / "kernel-metadata.json").read_text())
remote = json.loads((PULLED / "kernel-metadata.json").read_text())
cells = lambda path: [
    (cell["cell_type"], "".join(cell["source"]))
    for cell in json.loads(path.read_text())["cells"]
]
assert cells(PACKAGE / local["code_file"]) == cells(PULLED / remote["code_file"])
for key in ("id", "machine_shape", "enable_gpu", "enable_internet", "is_private", "competition_sources", "model_sources", "docker_image"):
    assert local[key] == remote[key], key
assert remote["id_no"] == 138611789
assert sha(PACKAGE / "raw_call_capture.py") == sha(EXP / "raw_call_capture.py")
DEST.mkdir(parents=True, exist_ok=True)
for path in (PULLED / remote["code_file"], PULLED / "kernel-metadata.json", PACKAGE / "config.yaml", PACKAGE / "raw_call_capture.py"):
    (DEST / path.name).write_bytes(path.read_bytes())
files = [
    "config.yaml", f"{EXP.name}_inference.py", "raw_call_capture.py",
    "prepare_notebooks.py", "skill/SKILL.md", "skill/scripts/control.py",
    "skill/assets/editor.py", "assets/parent_config.yaml",
]
archive_path = EXP / "assets/execution_raw_diagnostic_v1_source.zip"
if not archive_path.exists():
    with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name in files:
            archive.write(EXP / name, name)
with zipfile.ZipFile(archive_path) as archive:
    assert all(archive.read(name) == (EXP / name).read_bytes() for name in files)
proof = {
    "kernel_id": KERNEL, "kernel_version": 4,
    "diagnostic_id": "requests_7505_raw_v1", "task_ids": ["requests_7505"],
    "worker_status": str(api.kernels_status(KERNEL).status).split(".")[-1],
    "observed_at": datetime.now(UTC).isoformat(),
    "pulled_source_cells_match": True, "pulled_metadata_match": True,
    "resource": remote["machine_shape"], "internet_enabled": False,
    "source_sha256": sha(EXP / f"{EXP.name}_inference.py"),
    "config_sha256": sha(PACKAGE / "config.yaml"),
    "capture_source_sha256": sha(EXP / "raw_call_capture.py"),
    "source_archive": str(archive_path.relative_to(EXP)),
    "source_archive_sha256": sha(archive_path),
    "package_notebook_sha256": sha(PACKAGE / local["code_file"]),
    "deployment_evidence": str(DEST.relative_to(EXP)),
    "quota": json.loads((EXP / "artifacts/quota_before_raw_diagnostic.json").read_text()),
    "quota_observed_at": "2026-10-20T21:59:28+09:00",
    "quota_multiplier": 2,
    "quota_multiplier_source": "https://www.kaggle.com/competitions/gemma-4-developer-agent/overview/upgraded-accelerators",
    "performance_result": False, "execution_finished_normally": False,
    "local_test_count": 61,
}
metrics_path = EXP / "metrics.json"
metrics = json.loads(metrics_path.read_text())
metrics["evidence"]["execution_runs"]["inference_v4_diagnostic"] = proof
metrics["evidence"].setdefault("diagnostics", {})["requests_7505_raw_v1"] = {
    "task_ids": ["requests_7505"], "performance_result": False,
    "execution_run": "inference_v4_diagnostic",
}
metrics_path.write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n")
(DEST / "launch.json").write_text(json.dumps(proof, ensure_ascii=False, indent=2) + "\n")
print(json.dumps({k: proof[k] for k in ("kernel_version", "worker_status", "task_ids", "pulled_source_cells_match")}))
