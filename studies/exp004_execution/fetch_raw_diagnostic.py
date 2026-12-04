"""Fetch diagnostic evidence by exact version and verify content hashes."""

import argparse
import hashlib
import json
import time
from datetime import UTC, datetime
from pathlib import Path

import requests
from kaggle import api
from kagglesdk.kernels.types.kernels_api_service import ApiDownloadKernelOutputRequest

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
parser = argparse.ArgumentParser()
parser.add_argument("--kernel-version", type=int, default=4)
parser.add_argument("--diagnostic-id", default="requests_7505_raw_v1")
parser.add_argument("--run-key")
args = parser.parse_args()
assert args.kernel_version >= 4 and "/" not in args.diagnostic_id
ROOT = EXP / f"artifacts/kaggle_inference_v{args.kernel_version}"
PREFIX = f"artifacts/diagnostics/{args.diagnostic_id}/"
KERNEL = "kentookumura/exp004-budget-control-local-edit-inference"
files = {}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


with api.build_kaggle_client() as client:

    def fetch(name, digest=None):
        assert name.startswith(PREFIX)
        path = ROOT / name
        path.resolve().relative_to(ROOT.resolve())
        if path.is_file() and digest and sha(path.read_bytes()) == digest:
            files[name] = digest
            return path.read_bytes()
        request = ApiDownloadKernelOutputRequest()
        request.owner_slug, request.kernel_slug = KERNEL.split("/")
        request.version_number = args.kernel_version
        request.file_path = name
        for attempt in range(4):
            try:
                response = client.kernels.kernels_api_client.download_kernel_output(request)
                raw = response.content
                break
            except requests.RequestException as error:
                status = error.response.status_code if error.response is not None else None
                if status not in (None, 429) or attempt == 3:
                    raise RuntimeError(f"Output file HTTP {status}: {name}") from None
                time.sleep(15 if status == 429 else 3)
        if digest:
            assert sha(raw) == digest, name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
        files[name] = sha(raw)
        return raw

    manifest = json.loads(fetch(PREFIX + "manifest.json"))
    run_key = args.run_key or f"inference_v{args.kernel_version}_diagnostic"
    run = json.loads((EXP / "metrics.json").read_text())["evidence"]["execution_runs"][run_key]
    expected_ids = run.get("task_ids", ["requests_7505"])
    assert manifest["contract"]["source_sha256"] == run["source_sha256"]
    assert manifest["contract"]["task_ids"] == expected_ids
    seal = json.loads(fetch(PREFIX + "checkpoint_sha256.json"))
    selected = {name: digest for name, digest in seal.items() if "/agent/attempt_001/" in name}
    assert len([name for name in selected if name.endswith("/started.json")]) == len(expected_ids)
    for name, digest in selected.items():
        fetch(PREFIX + name, digest)
    starts = [
        json.loads((ROOT / PREFIX / name).read_text())
        for name in selected
        if name.endswith("/started.json")
    ]
    assert {start["instance_id"] for start in starts} == set(expected_ids)
    sessions = {start["session"] for start in starts}
    assert len(sessions) == 1, "Fetch resumed diagnostic sessions separately"
    session = sessions.pop()
    session_prefix = PREFIX + "sessions/" + session + "/"
    raw_seal = json.loads(fetch(session_prefix + "raw_calls_sha256.json"))
    for name, digest in raw_seal.items():
        fetch(session_prefix + "raw_calls/" + name, digest)
    for name in ("finished.json", "runtime.json", "vllm.log"):
        fetch(session_prefix + name)
    for name in (
        "summary.json",
        "task_results.json",
        "metrics.json",
        "official_compile.json",
        "reused_environment_audit.json",
    ):
        fetch(PREFIX + name)

report = {
    "observed_at": datetime.now(UTC).isoformat(),
    "kernel_version": args.kernel_version,
    "method": "DownloadKernelOutput with exact version_number and path",
    "source_sha256_verified": True,
    "selected_task_ids": expected_ids,
    "selected_task_files_verified": len(selected),
    "raw_capture_files_verified": len(raw_seal),
    "all_selected_task_evidence_downloaded": True,
    "full_output_downloaded": False,
    "session": session,
    "files_sha256": files,
}
(ROOT / "download_audit.json").write_text(json.dumps(report, indent=2) + "\n")
print(json.dumps({key: value for key, value in report.items() if key != "files_sha256"}))
