"""Read one historical manifest using an explicit API version label.

This probe never starts or changes a Kaggle run and downloads at most 2 MiB.
It intentionally bypasses the version-ignoring Kaggle CLI 2.2.4 wrapper.
"""

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import requests
from kaggle.api.kaggle_api_extended import KaggleApi
from kagglesdk.kernels.types.kernels_api_service import (
    ApiGetKernelRequest,
    ApiGetKernelSessionStatusRequest,
    ApiListKernelSessionOutputRequest,
)


def main():
    root = Path(__file__).resolve().parents[2]
    artifacts = root / "experiments/exp005_external_rebench_edit_sft/artifacts"
    owner = "kentookumura"
    slug = "exp005-external-rebench-edit-sft-deps-worker-001"
    version = 8
    filename = "artifacts/task_dependencies/input_manifest.json"
    saved = artifacts / "kaggle_metadata/deps_worker_001-v8-manifest.json"
    expected_sha = hashlib.sha256(saved.read_bytes()).hexdigest()
    report = {
        "checked_at_utc": datetime.now(UTC).isoformat(),
        "kernel": f"{owner}/{slug}",
        "requested_version_label": f"v{version}",
        "filename": filename,
        "expected_sha256": expected_sha,
    }
    api = KaggleApi()
    api.authenticate()
    manifest_url = None
    with api.build_kaggle_client() as client:
        service = client.kernels.kernels_api_client
        latest = ApiGetKernelRequest()
        latest.user_name, latest.kernel_slug = owner, slug
        metadata = service.get_kernel(latest).metadata.to_dict()
        report["latest_version"] = metadata["currentVersionNumber"]
        if report["latest_version"] <= version:
            raise RuntimeError("Probe must select a version older than the latest")
        status = ApiGetKernelSessionStatusRequest()
        status.user_name, status.kernel_slug = owner, slug
        status.version_label = f"v{version}"
        report["historical_status"] = service.get_kernel_session_status(status).to_dict()
        request = ApiListKernelSessionOutputRequest()
        request.user_name, request.kernel_slug = owner, slug
        request.version_label = f"v{version}"
        request.page_size = 200
        for page in range(50):
            response = service.list_kernel_session_output(request)
            for item in response.files or []:
                if item.file_name == filename:
                    manifest_url = item.url
                    break
            if manifest_url or not response.next_page_token:
                report["listing_pages"] = page + 1
                break
            request.page_token = response.next_page_token
    if not manifest_url:
        raise RuntimeError("Historical manifest absent within bounded output listing")
    data = bytearray()
    with requests.get(manifest_url, stream=True, timeout=(20, 60)) as response:
        response.raise_for_status()
        for chunk in response.iter_content(64 * 1024):
            data.extend(chunk)
            if len(data) > 2 * 1024 * 1024:
                raise RuntimeError("Refusing manifest larger than 2 MiB")
    report["downloaded_bytes"] = len(data)
    report["downloaded_sha256"] = hashlib.sha256(data).hexdigest()
    report["matches_saved_historical_manifest"] = report["downloaded_sha256"] == expected_sha
    if not report["matches_saved_historical_manifest"]:
        raise RuntimeError("Downloaded manifest differs from saved historical evidence")
    json.loads(data)
    (artifacts / "historical_output_probe.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    try:
        main()
    except requests.RequestException as error:
        # Signed download URLs and authentication headers must not reach logs.
        response = getattr(error, "response", None)
        print(json.dumps({
            "error_type": type(error).__name__,
            "http_status": response.status_code if response is not None else None,
        }))
        raise SystemExit(1) from None
