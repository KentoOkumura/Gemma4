"""Download and verify the complete version 9 checkpoint without launching a run."""

import hashlib
import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

import requests
from kaggle import api
from kagglesdk.kernels.types.kernels_api_service import ApiDownloadKernelOutputRequest

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
ROOT = EXP / "artifacts/kaggle_inference_v9"
PREFIX = "artifacts/full_generation_v6/budget_control_local_edit/"
files = {}
with api.build_kaggle_client() as client:
    def fetch(name, digest=None):
        path = ROOT / name
        path.resolve().relative_to(ROOT.resolve())
        earlier = EXP / "artifacts/kaggle_inference_v8" / name
        if path.is_file():
            raw = path.read_bytes()
        elif digest and earlier.is_file() and hashlib.sha256(earlier.read_bytes()).hexdigest() == digest:
            raw = earlier.read_bytes()
        else:
            request = ApiDownloadKernelOutputRequest()
            request.owner_slug = "kentookumura"
            request.kernel_slug = "exp004-budget-control-local-edit-inference"
            request.version_number = 9
            request.file_path = name
            for attempt in range(6):
                try:
                    time.sleep(0.5)
                    raw = client.kernels.kernels_api_client.download_kernel_output(request).content
                    break
                except requests.RequestException as error:
                    status = error.response.status_code if error.response is not None else None
                    if status not in (None, 429) or attempt == 5:
                        raise RuntimeError(f"Download HTTP {status}: {name}") from None
                    print(f"Retrying download after HTTP {status}", flush=True)
                    time.sleep(min(15 * (attempt + 1), 60))
        actual = hashlib.sha256(raw).hexdigest()
        if digest:
            assert actual == digest, name
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
        files[name] = actual
        return raw

    manifest = json.loads(fetch(PREFIX + "manifest.json"))
    run = json.loads((EXP / "metrics.json").read_text())["evidence"]["execution_runs"]["inference_v9_full_generation_v6_resume"]
    assert manifest["contract"]["source_sha256"] == run["source_sha256"]
    seal = json.loads(fetch(PREFIX + "checkpoint_sha256.json"))

    def fetch_sealed(item):
        name, digest = item
        fetch(PREFIX + name, digest)

    with ThreadPoolExecutor(max_workers=1) as pool:
        for index, _ in enumerate(pool.map(fetch_sealed, seal.items()), 1):
            if index % 100 == 0:
                print(f"Verified {index}/{len(seal)} checkpoint files", flush=True)
    for name in ("summary.json", "task_results.json", "metrics.json", "official_compile.json", "reused_environment_audit.json"):
        fetch(PREFIX + name)
    sessions = {
        json.loads((ROOT / PREFIX / name).read_text())["session"]
        for name in seal if name.endswith("/started.json") and "/agent/" in name
    }
    for session in sessions:
        for name in ("runtime.json", "generation_error.json", "vllm.log"):
            fetch(PREFIX + "sessions/" + session + "/" + name)
report = {
    "observed_at": datetime.now(UTC).isoformat(), "kernel_version": 9,
    "source_sha256_verified": True, "full_checkpoint_downloaded": True,
    "sealed_files_verified": len(seal), "files_sha256": files,
}
(ROOT / "download_full_audit.json").write_text(json.dumps(report, indent=2) + "\n")
print(json.dumps({key: value for key, value in report.items() if key != "files_sha256"}))
