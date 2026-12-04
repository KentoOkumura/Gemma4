"""Recover the completed v4 wheel bundle with bounded download memory."""

import hashlib
import json
import sys
from contextlib import contextmanager
from pathlib import Path

import requests
from kaggle.api.kaggle_api_extended import ApiListKernelSessionOutputRequest, KaggleApi
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

root = Path(__file__).resolve().parents[2]
experiment = root / "experiments/exp005_external_rebench_edit_sft"
sys.path.insert(0, str(experiment))
from run_execution import verify_manifest  # noqa: E402

session = requests.Session()
session.mount(
    "https://",
    HTTPAdapter(
        max_retries=Retry(
            total=5,
            connect=5,
            read=3,
            status=3,
            backoff_factor=2,
            status_forcelist=(429, 500, 502, 503, 504),
        )
    ),
)


@contextmanager
def fetch(url):
    try:
        with session.get(url, stream=True, timeout=(30, 120)) as response:
            response.raise_for_status()
            yield response
    except requests.RequestException as error:
        raise SystemExit("Output download failed after retry: " + type(error).__name__) from None


expected_manifest_sha = "a0494316bb9bb8463574b2c57280428ff57ed3d1fd6b10f5a91bbaef5168b482"
destination = experiment / "artifacts/kaggle_outputs/build-v4/artifacts/training_wheels"
destination.mkdir(parents=True, exist_ok=True)
prefix = "artifacts/training_wheels/"
api = KaggleApi()
api.authenticate()
files = {}
token = None
with api.build_kaggle_client() as client:
    while True:
        request = ApiListKernelSessionOutputRequest()
        request.user_name = "kentookumura"
        request.kernel_slug = "exp005-external-rebench-edit-sft-build"
        api._set_paging(request, 200, token)
        response = client.kernels.kernels_api_client.list_kernel_session_output(request)
        if token is None:
            (experiment / "artifacts/kaggle_build_v4_completed.log").write_text(response.log or "")
        files.update(
            (item.file_name.removeprefix(prefix), item.url)
            for item in response.files or []
            if item.file_name.startswith(prefix)
        )
        token = response.next_page_token
        if not token:
            break
print(json.dumps({"output_files_available": len(files)}), flush=True)
with fetch(files["input_manifest.json"]) as response:
    manifest_bytes = response.content
assert hashlib.sha256(manifest_bytes).hexdigest() == expected_manifest_sha
manifest = json.loads(manifest_bytes)
for index, (name, expected_sha) in enumerate(manifest["files"].items(), 1):
    path = (destination / name).resolve()
    if not path.is_relative_to(destination.resolve()):
        raise ValueError("Wheel manifest path escapes destination")
    if path.is_file():
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() == expected_sha:
                continue
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".part")
    digest = hashlib.sha256()
    with fetch(files[name]) as response:
        with temporary.open("wb") as stream:
            for chunk in response.iter_content(chunk_size=1024 * 1024):
                stream.write(chunk)
                digest.update(chunk)
    if digest.hexdigest() != expected_sha:
        temporary.unlink()
        raise ValueError("Downloaded wheel bundle hash mismatch: " + name)
    temporary.replace(path)
    print(
        json.dumps({"downloaded": index, "total": len(manifest["files"]), "file": name}), flush=True
    )
(destination / "input_manifest.json").write_bytes(manifest_bytes)
verify_manifest(destination)
print(
    json.dumps(
        {
            "verified_manifest_sha256": expected_manifest_sha,
            "wheel_count": len(list(destination.glob("*.whl"))),
        }
    ),
    flush=True,
)
