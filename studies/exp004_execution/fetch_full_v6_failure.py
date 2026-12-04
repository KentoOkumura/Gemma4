"""Download exact version 8 checkpoint and server failure evidence."""

import argparse
import hashlib
import json
import time
from datetime import UTC, datetime
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests
from kaggle import api
from kagglesdk.kernels.types.kernels_api_service import ApiDownloadKernelOutputRequest

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
ROOT = EXP / "artifacts/kaggle_inference_v8"
PREFIX = "artifacts/full_generation_v6/budget_control_local_edit/"
files = {}
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--full-checkpoint", action="store_true")
args = parser.parse_args()

with api.build_kaggle_client() as client:
    def fetch(name, digest=None):
        path = ROOT / name
        path.resolve().relative_to(ROOT.resolve())
        if path.is_file():
            raw = path.read_bytes()
        else:
            req = ApiDownloadKernelOutputRequest()
            req.owner_slug = "kentookumura"
            req.kernel_slug = "exp004-budget-control-local-edit-inference"
            req.version_number = 8
            req.file_path = name
            for attempt in range(4):
                try:
                    raw = client.kernels.kernels_api_client.download_kernel_output(req).content
                    break
                except requests.RequestException as error:
                    status = error.response.status_code if error.response is not None else None
                    if status not in (None, 429) or attempt == 3:
                        raise RuntimeError(f"Download HTTP {status}: {name}") from None
                    time.sleep(10)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
        actual = hashlib.sha256(raw).hexdigest()
        if digest:
            assert actual == digest, name
        files[name] = actual
        return raw

    manifest = json.loads(fetch(PREFIX + "manifest.json"))
    run = json.loads((EXP / "metrics.json").read_text())["evidence"]["execution_runs"]["inference_v8_full_generation_v6"]
    assert manifest["contract"]["source_sha256"] == run["source_sha256"]
    assert len(manifest["contract"]["task_ids"]) == 129
    seal = json.loads(fetch(PREFIX + "checkpoint_sha256.json"))
    sessions = set()
    agent_seal = {name: digest for name, digest in seal.items() if "/agent/attempt_001/" in name}
    for name, digest in agent_seal.items():
        raw = fetch(PREFIX + name, digest)
        if name.endswith("/started.json"):
            sessions.add(json.loads(raw)["session"])
    if args.full_checkpoint:
        def fetch_sealed(item):
            name, digest = item
            fetch(PREFIX + name, digest)
        with ThreadPoolExecutor(max_workers=4) as pool:
            for index, _ in enumerate(pool.map(fetch_sealed, seal.items()), 1):
                if index % 100 == 0:
                    print(f"Verified {index}/{len(seal)} checkpoint files", flush=True)
    for name in ("summary.json", "task_results.json", "metrics.json", "official_compile.json", "reused_environment_audit.json"):
        fetch(PREFIX + name)
    for session in sorted(sessions):
        for name in ("runtime.json", "generation_error.json", "vllm.log"):
            fetch(PREFIX + "sessions/" + session + "/" + name)

report = {
    "observed_at": datetime.now(UTC).isoformat(), "kernel_version": 8,
    "exact_version_number": True, "source_sha256_verified": True,
    "sealed_files_verified": len(seal) if args.full_checkpoint else len(agent_seal),
    "full_checkpoint_files": len(seal), "full_checkpoint_downloaded": args.full_checkpoint,
    "sessions": sorted(sessions),
    "files_sha256": files,
}
(ROOT / ("download_full_audit.json" if args.full_checkpoint else "download_audit.json")).write_text(json.dumps(report, indent=2) + "\n")
print(json.dumps({key: value for key, value in report.items() if key != "files_sha256"}))
