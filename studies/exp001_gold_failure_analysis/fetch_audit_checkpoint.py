"""Fetch audit or rescoring evidence, binding every file to an explicit version."""

import argparse
import concurrent.futures
import hashlib
import json
import threading
import time
from pathlib import Path

import requests
from kaggle.api.kaggle_api_extended import KaggleApi
from kagglesdk.kernels.types.kernels_api_service import (
    ApiDownloadKernelOutputRequest,
    ApiListKernelSessionOutputRequest,
)

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp001_budget_fit_baseline"
parser = argparse.ArgumentParser()
parser.add_argument("--version", type=int, required=True)
parser.add_argument("--kind", choices=("audit", "rescore"), default="audit")
parser.add_argument("--use-file-list", action="store_true")
args = parser.parse_args()
output = EXP / f"artifacts/kaggle_{args.kind}_v{args.version}"
checksum_name = "audit_checkpoint_sha256.json" if args.kind == "audit" else "checkpoint_sha256.json"
checksums = json.loads((output / "artifacts" / checksum_name).read_text())
targets = {"artifacts/" + name: digest for name, digest in checksums.items()}
metrics = json.loads((EXP / "metrics.json").read_text())
run = metrics["evidence"]["evaluation_environment_repair"]["runs"][f"{args.kind}_v{args.version}"]
for name, key in (
    ("config.yaml", "config_sha256"),
    (f"exp001_budget_fit_baseline_{args.kind}.py", "source_sha256"),
):
    targets[name] = run[key]
api = KaggleApi()
api.authenticate()
urls = {}
local = threading.local()
stop = threading.Event()
if args.use_file_list:
    # The listing endpoint is latest-version only. Content hashes below still
    # bind every fetched file to the explicitly requested immutable checkpoint.
    with api.build_kaggle_client() as client:
        token = ""
        while True:
            request = ApiListKernelSessionOutputRequest()
            request.user_name = "kentookumura"
            request.kernel_slug = f"exp001-budget-fit-baseline-{args.kind}"
            api._set_paging(request, 200, token)
            for attempt in range(3):
                try:
                    response = client.kernels.kernels_api_client.list_kernel_session_output(request)
                    break
                except requests.RequestException as error:
                    code = error.response.status_code if error.response is not None else "network"
                    if code != 429 or attempt == 2:
                        print(json.dumps({"listing_failed": code}), flush=True)
                        raise SystemExit(1) from None
                    delay = int(error.response.headers.get("Retry-After", "30"))
                    print(json.dumps({"rate_limit_wait_seconds": min(delay, 60)}), flush=True)
                    time.sleep(min(max(delay, 1), 60))
            urls.update({item.file_name: item.url for item in response.files or []})
            token = response.next_page_token
            if not token:
                break


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def download(item):
    name, expected = item
    path = output / name
    if not path.resolve().is_relative_to(output.resolve()):
        raise ValueError("Evidence path escapes its output directory")
    if stop.is_set():
        return {"file": name, "status": "deferred_after_rate_limit"}
    request = ApiDownloadKernelOutputRequest()
    request.owner_slug = "kentookumura"
    request.kernel_slug = f"exp001-budget-fit-baseline-{args.kind}"
    request.version_number = args.version
    request.file_path = name
    try:
        if args.use_file_list:
            if name not in urls:
                return {"file": name, "status": "not_in_file_list"}
            if not hasattr(local, "session"):
                local.session = requests.Session()
            response = local.session.get(urls[name], timeout=(15, 60))
            response.raise_for_status()
            content = response.content
        else:
            with api.build_kaggle_client() as client:
                response = client.kernels.kernels_api_client.download_kernel_output(request)
                content = response.content
    except requests.RequestException as error:
        code = error.response.status_code if error.response is not None else "network"
        if code == 429:
            stop.set()
        return {"file": name, "status": code}
    if hashlib.sha256(content).hexdigest() != expected:
        return {"file": name, "status": "sha_mismatch"}
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".download")
    temporary.write_bytes(content)
    temporary.replace(path)
    return {"file": name, "status": "verified"}


missing = [
    (name, digest)
    for name, digest in targets.items()
    if not (output / name).exists() or sha(output / name) != digest
]
print(json.dumps({"kernel_version": args.version, "files_to_fetch": len(missing)}), flush=True)
failed = []
with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
    futures = [pool.submit(download, item) for item in missing]
    for index, future in enumerate(concurrent.futures.as_completed(futures), start=1):
        result = future.result()
        if result["status"] != "verified":
            failed.append(result)
            if result["status"] != "deferred_after_rate_limit":
                print(json.dumps(result), flush=True)
        if index % 100 == 0:
            print(
                json.dumps({"finished": index, "total": len(missing), "failed": len(failed)}),
                flush=True,
            )
remaining = [
    name
    for name, digest in targets.items()
    if not (output / name).exists() or sha(output / name) != digest
]
print(
    json.dumps(
        {
            "verified_files": len(targets) - len(remaining),
            "missing_count": len(remaining),
            "failed": failed,
        }
    ),
    flush=True,
)
raise SystemExit(1 if remaining else 0)
