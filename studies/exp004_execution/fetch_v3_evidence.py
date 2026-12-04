"""Fetch v3 outputs only after the returned manifest matches the deployed source."""

import argparse
import hashlib
import json
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime
from pathlib import Path

import requests
from kaggle import api
from kagglesdk.kernels.types.kernels_api_service import ApiListKernelSessionOutputRequest

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--latest", action="store_true", help="Probe latest output; still require the exact v3 source SHA")
args = parser.parse_args()
ROOT = EXP / "artifacts/kaggle_inference_v3"
PREFIX = "artifacts/budget_control_local_edit/"
ROOT.mkdir(parents=True, exist_ok=True)
items = {}
token = None
seen = set()
with api.build_kaggle_client() as client:
    while True:
        request = ApiListKernelSessionOutputRequest()
        request.user_name = "kentookumura"
        request.kernel_slug = "exp004-budget-control-local-edit-inference"
        if not args.latest:
            request.version_label = "3"
        api._set_paging(request, 200, token)
        for retry in range(5):
            try:
                response = client.kernels.kernels_api_client.list_kernel_session_output(request)
                break
            except requests.HTTPError as error:
                status = error.response.status_code
                if status != 429 or retry == 4:
                    raise RuntimeError(f"Output listing HTTP {status}") from None
                delay = min(45, int(error.response.headers.get("Retry-After", "30")))
                print(f"Output API rate limit; retrying in {delay}s.", flush=True)
                time.sleep(delay)
        for item in response.files or []:
            name = item.file_name
            (ROOT / name).resolve().relative_to(ROOT.resolve())
            items[name] = item.url
        token = response.next_page_token
        if not token:
            break
        assert token not in seen, "Repeated page token"
        seen.add(token)
        print(f"Listed {len(items)} files.", flush=True)
        time.sleep(1)
manifest_name = PREFIX + "manifest.json"
listing = {"observed_at": datetime.now(UTC).isoformat(), "requested_version_label": None if args.latest else "3", "files": sorted(items)}
(ROOT / "output_listing.json").write_text(json.dumps(listing, indent=2) + "\n")
if manifest_name not in items:
    print(json.dumps({"files": len(items), "v3_manifest_available": False, "first_files": sorted(items)[:12]}))
    raise SystemExit(2)


def get(name):
    for retry in range(4):
        try:
            response = requests.get(items[name], timeout=(15, 90))
            response.raise_for_status()
            return response.content
        except requests.RequestException:
            if retry == 3:
                raise RuntimeError(f"Output download failed: {name}") from None
            time.sleep(3)


raw = get(manifest_name)
manifest = json.loads(raw)
metrics = json.loads((EXP / "metrics.json").read_text())
expected_source = metrics["evidence"]["execution_runs"]["inference_v3"]["source_sha256"]
actual_source = manifest["contract"]["source_sha256"]
if actual_source != expected_source:
    print(json.dumps({"v3_manifest_available": False, "returned_source_sha256": actual_source, "expected_source_sha256": expected_source}))
    raise SystemExit(3)
target = ROOT / manifest_name
target.parent.mkdir(parents=True, exist_ok=True)
target.write_bytes(raw)
seal_name = PREFIX + "checkpoint_sha256.json"
expected = {}
if seal_name in items:
    seal_raw = get(seal_name)
    (ROOT / seal_name).write_bytes(seal_raw)
    expected = {PREFIX + name: digest for name, digest in json.loads(seal_raw).items()}


def fetch(name):
    path = ROOT / name
    if path.is_file() and name in expected and hashlib.sha256(path.read_bytes()).hexdigest() == expected[name]:
        return name
    raw = get(name)
    if name in expected:
        assert hashlib.sha256(raw).hexdigest() == expected[name], name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)
    return name


selected = [name for name in items if name.startswith(PREFIX)]
print(f"Verified v3 source; downloading {len(selected)} evidence files.", flush=True)
with ThreadPoolExecutor(max_workers=4) as pool:
    futures = [pool.submit(fetch, name) for name in selected]
    for index, future in enumerate(as_completed(futures), 1):
        future.result()
        if index % 100 == 0:
            print(f"Downloaded {index}/{len(selected)}", flush=True)
missing = sorted(expected.keys() - items.keys())
report = {
    "observed_at": datetime.now(UTC).isoformat(),
    "kernel_version": 3, "source_sha256_verified": True,
    "downloaded_files": len(selected), "sealed_files": len(expected),
    "missing_sealed_files": missing,
    "files_sha256": {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in selected},
}
(ROOT / "download_audit.json").write_text(json.dumps(report, indent=2) + "\n")
print(json.dumps({key: value for key, value in report.items() if key != "files_sha256"}))
