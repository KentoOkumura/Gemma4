"""Read-only check of version-pinned download and output-list API behavior."""

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import requests
from kaggle import api
from kagglesdk.kernels.types.kernels_api_service import (
    ApiDownloadKernelOutputRequest,
    ApiGetKernelRequest,
    ApiGetKernelSessionStatusRequest,
    ApiListKernelFilesRequest,
    ApiListKernelSessionOutputRequest,
)

OUT = Path(__file__).resolve().parent
OWNER = "kentookumura"
SLUG = "exp006-budget-aware-official-tools-inference"
result = {"observed_at": datetime.now(timezone.utc).isoformat(), "kernel": f"{OWNER}/{SLUG}"}

with api.build_kaggle_client() as client:
    service = client.kernels.kernels_api_client
    request = ApiGetKernelRequest()
    request.user_name, request.kernel_slug = OWNER, SLUG
    metadata = service.get_kernel(request).metadata
    result["metadata"] = {
        "id": metadata.id,
        "current_version_number": metadata.current_version_number,
        "last_run_time": str(metadata.last_run_time),
        "machine_shape": metadata.machine_shape,
    }
    request = ApiGetKernelSessionStatusRequest()
    request.user_name, request.kernel_slug = OWNER, SLUG
    status = service.get_kernel_session_status(request)
    result["worker_status"] = str(status.status)
    result["downloads"] = []
    for name in ("submission.zip", "artifacts/submission.zip", "__nonexistent_output_probe_20261026__.zip"):
        request = ApiDownloadKernelOutputRequest()
        request.owner_slug, request.kernel_slug = OWNER, SLUG
        request.version_number, request.file_path = 1, name
        record = {"path": name, "version": 1}
        try:
            with service.download_kernel_output(request) as response:
                payload = response.content
                record.update(
                    http_status=response.status_code,
                    bytes=len(payload),
                    sha256=hashlib.sha256(payload).hexdigest(),
                    content_type=response.headers.get("Content-Type"),
                    content_disposition=response.headers.get("Content-Disposition"),
                    is_zip=payload.startswith(b"PK\x03\x04"),
                )
        except requests.HTTPError as error:
            record["http_status"] = error.response.status_code
        result["downloads"].append(record)
        print(json.dumps(record), flush=True)
    for request_type, method, field, key in (
        (ApiListKernelFilesRequest, service.list_kernel_files, "name", "files_api_first_page"),
        (ApiListKernelSessionOutputRequest, service.list_kernel_session_output, "file_name", "session_output_first_page"),
    ):
        request = request_type()
        request.user_name, request.kernel_slug = OWNER, SLUG
        # List endpoints take a label, not a numeric version. Read latest only
        # after verifying latest is still version 1, then verify again below.
        assert metadata.current_version_number == 1
        request.page_size = 200
        try:
            response = method(request)
            result[key] = {
                "names": [getattr(item, field) for item in response.files],
                "next_page_token": response.next_page_token,
            }
        except requests.HTTPError as error:
            result[key] = {"http_status": error.response.status_code}
    request = ApiGetKernelRequest()
    request.user_name, request.kernel_slug = OWNER, SLUG
    assert service.get_kernel(request).metadata.current_version_number == 1
    result["recent_submissions"] = [
        {
            "ref": str(row.ref), "date": str(row.date), "file_name": row.file_name,
            "description": row.description, "status": str(row.status),
            "error_description": row.error_description,
        }
        for row in api.competition_submissions("gemma-4-developer-agent")
        if "exp006" in (row.description or "") or str(row.date).startswith("2026-10-26")
    ]

(OUT / "notebook_output_probe.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
print(json.dumps({key: value for key, value in result.items() if not key.endswith("first_page")}, ensure_ascii=False, indent=2))
