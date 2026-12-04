"""Fetch exact-version server-failure evidence from exp004 version 9."""

import hashlib
import json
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
        if path.is_file():
            raw = path.read_bytes()
        else:
            request = ApiDownloadKernelOutputRequest()
            request.owner_slug = "kentookumura"
            request.kernel_slug = "exp004-budget-control-local-edit-inference"
            request.version_number = 9
            request.file_path = name
            try:
                raw = client.kernels.kernels_api_client.download_kernel_output(request).content
            except requests.RequestException as error:
                status = error.response.status_code if error.response is not None else None
                raise RuntimeError(f"Download HTTP {status}: {name}") from None
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
        actual = hashlib.sha256(raw).hexdigest()
        if digest:
            assert actual == digest, name
        files[name] = actual
        return raw

    manifest = json.loads(fetch(PREFIX + "manifest.json"))
    run = json.loads((EXP / "metrics.json").read_text())["evidence"]["execution_runs"]["inference_v9_full_generation_v6_resume"]
    assert manifest["contract"]["source_sha256"] == run["source_sha256"]
    seal = json.loads(fetch(PREFIX + "checkpoint_sha256.json"))
    for name in ("summary.json", "task_results.json", "official_compile.json"):
        fetch(PREFIX + name)
    first_new = manifest["contract"]["task_ids"][2]
    key = hashlib.sha256(first_new.encode()).hexdigest()[:24]
    started_path = f"tasks/{key}/agent/attempt_001/started.json"
    started = json.loads(fetch(PREFIX + started_path, seal[started_path]))
    session = started["session"]
    session_prefix = PREFIX + "sessions/" + session + "/"
    for name in ("runtime.json", "generation_error.json", "server_health.jsonl", "server_failure.json", "raw_calls_sha256.json", "vllm.log"):
        fetch(session_prefix + name)
        print(f"Fetched {name}", flush=True)
    raw_seal = json.loads((ROOT / session_prefix / "raw_calls_sha256.json").read_text())
    def fetch_raw(item):
        name, digest = item
        fetch(session_prefix + "raw_calls/" + name, digest)
        return name
    with ThreadPoolExecutor(max_workers=4) as pool:
        for name in pool.map(fetch_raw, raw_seal.items()):
            print(f"Verified {name}", flush=True)
    last_key = hashlib.sha256(b"requests_7309").hexdigest()[:24]
    last_prefix = f"tasks/{last_key}/agent/attempt_001/"
    for name, digest in seal.items():
        if name.startswith(last_prefix):
            fetch(PREFIX + name, digest)
report = {
    "observed_at": datetime.now(UTC).isoformat(), "kernel_version": 9,
    "source_sha256_verified": True, "session": session,
    "raw_files_sha256_verified": len(raw_seal), "files_sha256": files,
}
(ROOT / "download_failure_audit.json").write_text(json.dumps(report, indent=2) + "\n")
print(json.dumps({key: value for key, value in report.items() if key != "files_sha256"}))
