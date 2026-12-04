"""Save and verify the evaluated v15 agent ZIP without preparing a submission."""

import hashlib
import io
import json
import zipfile
from datetime import UTC, datetime

from kaggle import api
from kagglesdk.kernels.types.kernels_api_service import ApiDownloadKernelOutputRequest
from prepare_v14_resume import EXP, save

ROOT = EXP / "artifacts/kaggle_inference_v15"
PREFIX = "artifacts/full_generation_v8/budget_control_local_edit/"
OUT = ROOT / PREFIX


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def main():
    request = ApiDownloadKernelOutputRequest()
    request.owner_slug = "kentookumura"
    request.kernel_slug = "exp004-budget-control-local-edit-inference"
    request.version_number = 15
    request.file_path = PREFIX + "submission.zip"
    with api.build_kaggle_client() as client:
        payload = client.kernels.kernels_api_client.download_kernel_output(request).content
    manifest = json.loads((OUT / "manifest.json").read_text())
    compiled = json.loads((OUT / "official_compile.json").read_text())
    assert compiled["passed"] is True
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        assert archive.testzip() is None
        assert len(archive.namelist()) == len(set(archive.namelist())) == 8
        members = {name: sha(archive.read(name)) for name in archive.namelist()}
    assert members == manifest["contract"]["agent_file_sha256"]
    path = OUT / "submission.zip"
    if path.exists():
        assert path.read_bytes() == payload
    path.write_bytes(payload)
    proof = {
        "observed_at": datetime.now(UTC).isoformat(),
        "kernel_version": 15,
        "archive": str(path.relative_to(EXP)),
        "archive_sha256": sha(payload),
        "member_sha256": members,
        "matches_evaluated_manifest": True,
        "official_compile_passed": True,
        "submission_packaging_config_changed": False,
    }
    save(ROOT / "agent_zip_audit.json", proof)
    print(json.dumps({k: v for k, v in proof.items() if k != "member_sha256"}))


if __name__ == "__main__":
    main()
