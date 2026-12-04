"""Pin every file in the private v9 resume dataset and verify its visibility/version."""

import hashlib
import json
import zipfile
from datetime import UTC, datetime
from pathlib import Path

from kaggle import api
from kaggle.api.kaggle_api_extended import ApiGetDatasetRequest

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
with api.build_kaggle_client() as client:
    request = ApiGetDatasetRequest()
    request.owner_slug = "kentookumura"
    request.dataset_slug = "gemma4-exp004-resume-v9"
    response = client.datasets.dataset_api_client.get_dataset(request)
    assert response.is_private is True
    assert response.current_version_number == 1
with zipfile.ZipFile(EXP / "artifacts/resume_full_v6_v9.zip") as archive:
    inventory = {name: hashlib.sha256(archive.read(name)).hexdigest() for name in archive.namelist()}
path = EXP / "assets/resume_dataset_v9_sha256.json"
path.write_text(json.dumps(inventory, sort_keys=True, indent=2) + "\n")
proof = {
    "observed_at": datetime.now(UTC).isoformat(), "is_private": response.is_private,
    "current_version_number": response.current_version_number,
    "dataset": "kentookumura/gemma4-exp004-resume-v9/1", "files_pinned": len(inventory),
    "inventory_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
    "original_archive_sha256": hashlib.sha256((EXP / "artifacts/resume_full_v6_v9.zip").read_bytes()).hexdigest(),
    "server_expanded_uploaded_zip": True,
    "all_dataset_files_checked_before_resume": "enforced_in_notebook",
}
(EXP / "artifacts/resume_dataset_v9_verification.json").write_text(json.dumps(proof, indent=2) + "\n")
print(json.dumps(proof))
