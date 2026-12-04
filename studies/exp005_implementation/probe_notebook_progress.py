"""Read exact-version metadata, output inventories, and bounded logs; no mutations."""

import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

from kaggle.api.kaggle_api_extended import KaggleApi
from kagglesdk.kernels.types.kernels_api_service import (
    ApiGetKernelRequest,
    ApiGetKernelSessionLogsStreamRequest,
    ApiListKernelSessionOutputRequest,
)

root = Path(__file__).resolve().parents[2]
artifacts = root / "experiments/exp005_external_rebench_edit_sft/artifacts"
targets = [("deps-worker-002", 2), ("deps-saved-w1-002", 1)]


def safe(text):
    return re.sub(r"https?://[^\s\"<>]+", "[URL omitted]", text)[:16000]


def probe(target):
    suffix, version = target
    slug = "exp005-external-rebench-edit-sft-" + suffix
    kernel = "kentookumura/" + slug
    api = KaggleApi()
    api.authenticate()
    row = {"kernel": kernel, "version": version, "at_utc": datetime.now(UTC).isoformat()}
    row["status"] = api.kernels_status(kernel).to_dict()
    with api.build_kaggle_client() as client:
        request = ApiGetKernelRequest()
        request.user_name, request.kernel_slug = "kentookumura", slug
        try:
            result = client.kernels.kernels_api_client.get_kernel(request)
            row["metadata"] = result.metadata.to_dict()
        except Exception as error:
            row["metadata_error"] = safe(str(error))
        request = ApiListKernelSessionOutputRequest()
        request.user_name, request.kernel_slug = "kentookumura", slug
        request.page_size = 10
        try:
            result = client.kernels.kernels_api_client.list_kernel_session_output(request)
            row["latest_published_outputs"] = {
                "files": [
                    {k: v for k, v in item.to_dict().items() if k != "url"} for item in result.files
                ],
                "has_more_files": bool(result.next_page_token),
                "log": safe(result.log),
            }
        except Exception as error:
            row["latest_published_outputs_error"] = safe(str(error))

        request = ApiGetKernelSessionLogsStreamRequest()
        request.user_name, request.kernel_slug = "kentookumura", slug
        request.wait_for_logs_url_seconds = 5
        http = client._http_client
        http._init_session()
        prepared = http._prepare_request(
            "kernels.KernelsApiService", "GetKernelSessionLogsStream", request
        )
        row["version_log"] = {}
        try:
            with http._session.send(prepared, stream=True, timeout=(10, 20)) as response:
                row["version_log"]["http_status"] = response.status_code
                row["version_log"]["content_type"] = response.headers.get("Content-Type")
                chunks, count = [], 0
                try:
                    for chunk in response.iter_content(chunk_size=1024):
                        chunks.append(chunk)
                        count += len(chunk)
                        if count >= 16000:
                            break
                finally:
                    row["version_log"]["body"] = safe(b"".join(chunks).decode(errors="replace"))
        except Exception as error:
            row["version_log"]["error_type"] = type(error).__name__
    return row


with ThreadPoolExecutor(max_workers=2) as pool:
    rows = list(pool.map(probe, targets))
path = artifacts / "notebook_progress_probe_current.json"
path.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n")
print(json.dumps(rows, ensure_ascii=False, indent=2))
