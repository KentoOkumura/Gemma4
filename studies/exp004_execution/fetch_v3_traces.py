"""Fetch exact v3 diagnostic files directly, avoiding unrelated runtime files."""

import hashlib
import json
import time
from datetime import UTC, datetime
from pathlib import Path

import requests
from kaggle import api
from kagglesdk.kernels.types.kernels_api_service import ApiDownloadKernelOutputRequest

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
ROOT = EXP / "artifacts/kaggle_inference_v3"
PREFIX = "artifacts/budget_control_local_edit/"
ROOT.mkdir(parents=True, exist_ok=True)
files = {}

with api.build_kaggle_client() as client:
    def fetch(name, digest=None):
        path = ROOT / name
        path.resolve().relative_to(ROOT.resolve())
        if path.is_file() and digest and hashlib.sha256(path.read_bytes()).hexdigest() == digest:
            files[name] = digest
            return path.read_bytes()
        request = ApiDownloadKernelOutputRequest()
        request.owner_slug = "kentookumura"
        request.kernel_slug = "exp004-budget-control-local-edit-inference"
        request.version_number = 3
        request.file_path = name
        for attempt in range(4):
            try:
                response = client.kernels.kernels_api_client.download_kernel_output(request)
                raw = response.content
                break
            except requests.RequestException as error:
                status = error.response.status_code if error.response is not None else None
                if status is None and attempt < 3:
                    time.sleep(3)
                    continue
                if status != 429 or attempt == 3:
                    raise RuntimeError(f"Output file HTTP {status}: {name}") from None
                time.sleep(min(45, int(error.response.headers.get("Retry-After", "30"))))
        if digest:
            assert hashlib.sha256(raw).hexdigest() == digest, name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
        files[name] = hashlib.sha256(raw).hexdigest()
        return raw

    raw = fetch(PREFIX + "manifest.json")
    manifest = json.loads(raw)
    metrics = json.loads((EXP / "metrics.json").read_text())
    expected_source = metrics["evidence"]["execution_runs"]["inference_v3"]["source_sha256"]
    assert manifest["contract"]["source_sha256"] == expected_source, "Returned output is not v3"
    print("Direct download verified exact v3 source.", flush=True)
    seal = json.loads(fetch(PREFIX + "checkpoint_sha256.json"))
    selected = [name for name, digest in seal.items()
                if not (ROOT / (PREFIX + name)).is_file()
                or hashlib.sha256((ROOT / (PREFIX + name)).read_bytes()).hexdigest() != digest]
    print(f"Retrieving {len(selected)} missing sealed files.", flush=True)
    for index, relative in enumerate(selected, 1):
        fetch(PREFIX + relative, seal[relative])
        if index % 10 == 0:
            print(f"Verified {index}/{len(selected)} diagnostic files.", flush=True)
        time.sleep(0.25)

report = {
    "observed_at": datetime.now(UTC).isoformat(), "kernel_version": 3,
    "method": "DownloadKernelOutput with exact version_number and file_path",
    "source_sha256_verified": True, "diagnostic_files_verified": len(selected),
    "sealed_files_total": len(seal), "files_sha256": files,
    "full_output_downloaded": False, "all_sealed_files_downloaded": True,
}
(ROOT / "diagnostic_download_audit.json").write_text(json.dumps(report, indent=2) + "\n")
print(json.dumps({key: value for key, value in report.items() if key != "files_sha256"}))
