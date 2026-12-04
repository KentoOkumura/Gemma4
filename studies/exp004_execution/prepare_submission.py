"""Pin the evaluated version-10 ZIP and configure a CPU-only submission notebook."""

import hashlib
import io
import json
import zipfile
from datetime import UTC, datetime
from pathlib import Path

import yaml
from kaggle import api
from kagglesdk.kernels.types.kernels_api_service import ApiDownloadKernelOutputRequest

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
OUTPUT = EXP / "artifacts/submission_v1"
OUTPUT.mkdir(parents=True, exist_ok=True)
PREFIX = "artifacts/full_generation_v6/budget_control_local_edit/"
SAVED = EXP / "artifacts/kaggle_inference_v10" / PREFIX
SHA = "6419169586586e2ca69e33074053f0622f6f7dc856a555943953bb41ff7e65aa"


def sha(payload):
    return hashlib.sha256(payload).hexdigest()


request = ApiDownloadKernelOutputRequest()
request.owner_slug = "kentookumura"
request.kernel_slug = "exp004-budget-control-local-edit-inference"
request.version_number = 10
request.file_path = PREFIX + "submission.zip"
with api.build_kaggle_client() as client:
    payload = client.kernels.kernels_api_client.download_kernel_output(request).content
assert sha(payload) == SHA, "Version 10 ZIP differs from the evaluated archive"
manifest = json.loads((SAVED / "manifest.json").read_text())
compiled = json.loads((SAVED / "official_compile.json").read_text())
assert compiled["passed"] is True
with zipfile.ZipFile(io.BytesIO(payload)) as archive:
    assert archive.testzip() is None
    assert len(archive.namelist()) == len(set(archive.namelist()))
    members = {name: sha(archive.read(name)) for name in sorted(archive.namelist())}
assert members == manifest["contract"]["agent_file_sha256"]
asset = EXP / "assets/submission_v10.zip"
if asset.exists():
    assert asset.read_bytes() == payload
asset.write_bytes(payload)
(OUTPUT / "evaluated_submission.zip").write_bytes(payload)
config_path = EXP / "config.yaml"
snapshot = OUTPUT / "evaluation_config_before_submission.yaml"
if not snapshot.exists():
    snapshot.write_bytes(config_path.read_bytes())
config = yaml.safe_load(config_path.read_text())
config["runtime"]["submission_packaging"] = {
    "output_file": "submission.zip",
    "archive": "assets/submission_v10.zip",
    "archive_sha256": SHA,
    "file_sha256": members,
    "evaluated_kernel": "kentookumura/exp004-budget-control-local-edit-inference",
    "evaluated_kernel_version": 10,
}
config["runtime"]["kaggle"]["submission"] = {
    "enable_gpu": False, "enable_internet": False, "machine_shape": None,
    "dataset_sources": [], "model_sources": [], "kernel_sources": [],
    "docker_image": config["runtime"]["kaggle"]["inference"]["docker_image"],
    "docker_image_pinning_type": "original",
    "include_experiment_sources": False,
    "bootstrap_files": ["config.yaml", f"{EXP.name}_submission.py", "assets/submission_v10.zip"],
}
config_path.write_text(yaml.safe_dump(config, sort_keys=False, allow_unicode=True, width=1000))
report = {
    "observed_at": datetime.now(UTC).isoformat(),
    "kernel": request.owner_slug + "/" + request.kernel_slug,
    "kernel_version": 10, "output_file": request.file_path,
    "submission_sha256": SHA, "file_sha256": members,
    "official_compile": compiled,
    "exact_version_download_verified": True,
    "public_evaluation_manifest_members_match": True,
    "parser_guard_in_submission": False,
}
(OUTPUT / "evaluated_zip_audit.json").write_text(json.dumps(report, indent=2) + "\n")
print(json.dumps(report, indent=2))
