"""Fetch exact version 10 final results and optionally every sealed checkpoint file."""

import argparse
import hashlib
import json
import shutil
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

import requests
from kaggle import api
from kagglesdk.kernels.types.kernels_api_service import ApiDownloadKernelOutputRequest, ApiListKernelSessionOutputRequest

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
ROOT = EXP / "artifacts/kaggle_inference_v10"
PREFIX = "artifacts/full_generation_v6/budget_control_local_edit/"
OLD = EXP / "artifacts/kaggle_inference_v9"
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--full-checkpoint", action="store_true")
args = parser.parse_args()
files = {}
reused = []
urls = {}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


with api.build_kaggle_client() as client:
    def fetch(name, digest=None):
        path = ROOT / name
        path.resolve().relative_to(ROOT.resolve())
        if not path.is_file() and digest:
            old = OLD / name
            if old.is_file() and sha(old.read_bytes()) == digest:
                path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(old, path)
                reused.append(name)
        if path.is_file():
            raw = path.read_bytes()
        else:
            request = ApiDownloadKernelOutputRequest()
            request.owner_slug = "kentookumura"
            request.kernel_slug = "exp004-budget-control-local-edit-inference"
            request.version_number = 10
            request.file_path = name
            for attempt in range(5):
                try:
                    if name in urls:
                        response = requests.get(urls[name], timeout=(15, 90))
                        response.raise_for_status()
                        raw = response.content
                    else:
                        raw = client.kernels.kernels_api_client.download_kernel_output(request).content
                    break
                except requests.RequestException as error:
                    status = error.response.status_code if error.response is not None else None
                    if status not in (None, 429, 500, 502, 503) or attempt == 4:
                        raise RuntimeError(f"Download HTTP {status}: {name}") from None
                    time.sleep(10)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
        actual = sha(raw)
        if digest and actual != digest:
            raise ValueError(f"SHA mismatch: {name}")
        files[name] = actual
        return raw

    manifest = json.loads(fetch(PREFIX + "manifest.json"))
    run = json.loads((EXP / "metrics.json").read_text())["evidence"]["execution_runs"]["inference_v10_full_generation_v6_parser_guard"]
    assert manifest["contract"]["source_sha256"] == run["source_sha256"]
    seal = json.loads(fetch(PREFIX + "checkpoint_sha256.json"))
    for name in ("summary.json", "task_results.json", "official_compile.json", "metrics.json", "evaluation_environment.json", "pytest_plugin_preflight.json", "reused_environment_audit.json"):
        fetch(PREFIX + name)
    summary = json.loads((ROOT / PREFIX / "summary.json").read_text())
    assert summary["states"] == {"finished": 129}
    key = hashlib.sha256(b"requests_7205").hexdigest()[:24]
    started_name = f"tasks/{key}/agent/attempt_001/started.json"
    started = json.loads(fetch(PREFIX + started_name, seal[started_name]))
    session = started["session"]
    session_prefix = PREFIX + "sessions/" + session + "/"
    for name in ("runtime.json", "finished.json", "server_health.jsonl", "vllm.log", "raw_calls_sha256.json"):
        fetch(session_prefix + name)
    raw_seal = json.loads((ROOT / session_prefix / "raw_calls_sha256.json").read_text())
    with ThreadPoolExecutor(max_workers=4) as pool:
        for _ in pool.map(lambda item: fetch(session_prefix + "raw_calls/" + item[0], item[1]), raw_seal.items()):
            pass
    print(json.dumps({"summary": summary, "session": session, "raw_files_verified": len(raw_seal), "sealed_files_total": len(seal)}), flush=True)
    if args.full_checkpoint:
        wanted = {PREFIX + name for name in seal}
        token = None
        seen = set()
        while not wanted <= urls.keys():
            request = ApiListKernelSessionOutputRequest()
            request.user_name = "kentookumura"
            request.kernel_slug = "exp004-budget-control-local-edit-inference"
            api._set_paging(request, 200, token)
            response = client.kernels.kernels_api_client.list_kernel_session_output(request)
            for item in response.files or []:
                if item.file_name in wanted:
                    urls[item.file_name] = item.url
                elif item.file_name == PREFIX + "manifest.json":
                    current = requests.get(item.url, timeout=(15, 90))
                    current.raise_for_status()
                    assert sha(current.content) == files[PREFIX + "manifest.json"], "Latest listing is not version 10"
            token = response.next_page_token
            if not token:
                break
            assert token not in seen
            seen.add(token)
        assert wanted <= urls.keys(), f"Missing {len(wanted - urls.keys())} sealed files"
        print(f"Located all {len(wanted)} checkpoint files; manifest and seal pinned to version 10", flush=True)
        priority = {hashlib.sha256(i.encode()).hexdigest()[:24] for i in ("fastapi_14851", "fastapi_15800")}
        ordered = sorted(seal.items(), key=lambda item: (not any(k in item[0] for k in priority), item[0]))
        with ThreadPoolExecutor(max_workers=4) as pool:
            for index, _ in enumerate(pool.map(lambda item: fetch(PREFIX + item[0], item[1]), ordered), 1):
                if index % 100 == 0:
                    print(f"Checkpoint verified {index}/{len(seal)}", flush=True)

report = {
    "observed_at": datetime.now(UTC).isoformat(), "kernel_version": 10,
    "method": "Version 10 core through DownloadKernelOutput; listed checkpoint downloads SHA-verified against exact-version manifest and seal",
    "source_sha256_verified": True, "session": session,
    "raw_files_verified": len(raw_seal), "checkpoint_files_total": len(seal),
    "full_checkpoint_verified": args.full_checkpoint,
    "checkpoint_files_verified": sum(PREFIX + name in files for name in seal),
    "files_reused_from_v9_after_sha_verification": len(reused),
    "files_sha256": files,
}
(ROOT / ("download_full_audit.json" if args.full_checkpoint else "download_core_audit.json")).write_text(json.dumps(report, indent=2) + "\n")
shutil.copyfile("/tmp/exp004-inference-v10-final.log", ROOT / "final.log")
print(json.dumps({key: value for key, value in report.items() if key != "files_sha256"}), flush=True)
