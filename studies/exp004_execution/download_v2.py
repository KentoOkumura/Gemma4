"""Fetch completed exp004 evidence; keep signed download URLs only in memory."""

import argparse
import hashlib
import json
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import requests
from kaggle import api
from kagglesdk.kernels.types.kernels_api_service import ApiListKernelSessionOutputRequest

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--notebook", choices=("control", "inference"), required=True)
args = parser.parse_args()
EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
variant = "budget_fit" if args.notebook == "control" else "budget_control_local_edit"
root = EXP / "artifacts" / f"kaggle_{args.notebook}_v2"
prefix = f"artifacts/{variant}/"
slug = f"exp004-budget-control-local-edit-{args.notebook}"
root.mkdir(parents=True, exist_ok=True)
items = {}
token = None
seen = set()
saved_log = None
with api.build_kaggle_client() as client:
    while True:
        request = ApiListKernelSessionOutputRequest()
        request.user_name = "kentookumura"
        request.kernel_slug = slug
        api._set_paging(request, 200, token)
        for retry in range(5):
            try:
                response = client.kernels.kernels_api_client.list_kernel_session_output(request)
                break
            except requests.HTTPError as error:
                if error.response.status_code != 429 or retry == 4:
                    raise RuntimeError(f"Output listing HTTP {error.response.status_code}") from None
                time.sleep(min(60, int(error.response.headers.get("Retry-After", "30"))))
        if saved_log is None and response.log:
            saved_log = response.log
        for item in response.files or []:
            name = item.file_name
            if name.startswith(prefix):
                (root / name).resolve().relative_to(root.resolve())
                items[name] = item.url
        token = response.next_page_token
        if not token:
            break
        if token in seen:
            raise RuntimeError("Repeated output page token")
        seen.add(token)
        time.sleep(1)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


expected = {}


def fetch(name):
    path = root / name
    digest = expected.get(name)
    if path.is_file() and digest and sha(path) == digest:
        return "existing_verified"
    path.parent.mkdir(parents=True, exist_ok=True)
    for retry in range(4):
        try:
            response = requests.get(items[name], timeout=(15, 90))
            response.raise_for_status()
            raw = response.content
            if digest and hashlib.sha256(raw).hexdigest() != digest:
                raise ValueError("SHA mismatch")
            temporary = path.with_name(path.name + ".download")
            temporary.write_bytes(raw)
            temporary.replace(path)
            return "downloaded"
        except Exception as error:
            if retry == 3:
                raise RuntimeError(f"Download failed: {name}, {type(error).__name__}") from None
            time.sleep(2 * (retry + 1))


seal_name = prefix + "checkpoint_sha256.json"
fetch(seal_name)
sealed = json.loads((root / seal_name).read_text())
expected = {prefix + name: digest for name, digest in sealed.items()}
missing = expected.keys() - items.keys()
if missing:
    raise RuntimeError(f"Missing sealed output: {sorted(missing)}")
print(f"{args.notebook}: {len(items)} output files; {len(expected)} sealed files", flush=True)
counts = Counter()
with ThreadPoolExecutor(max_workers=4) as pool:
    futures = [pool.submit(fetch, name) for name in sorted(items)]
    for index, future in enumerate(as_completed(futures), 1):
        counts[future.result()] += 1
        if index % 200 == 0:
            print(f"{args.notebook}: ready {index}/{len(items)}", flush=True)
for name, digest in expected.items():
    assert sha(root / name) == digest, name
if saved_log:
    (root / (slug + ".log")).write_text(saved_log)
report = {
    "kernel_id": "kentookumura/" + slug,
    "kernel_version": 2,
    "api_version_label": None,
    "checkpoint_files_verified": len(expected),
    "downloaded_files": len(items),
    "files_sha256": {name: sha(root / name) for name in sorted(items)},
    **counts,
}
(root / "download_audit.json").write_text(json.dumps(report, indent=2) + "\n")
print(json.dumps({k: v for k, v in report.items() if k != "files_sha256"}), flush=True)
