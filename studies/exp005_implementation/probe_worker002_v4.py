"""Verify the latest version identity, then inspect its source and output inventory."""

import hashlib
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

from kaggle.api.kaggle_api_extended import KaggleApi
from kagglesdk.kernels.types.kernels_api_service import (
    ApiGetKernelRequest,
    ApiGetKernelSessionStatusRequest,
    ApiListKernelSessionOutputRequest,
)

root = Path(__file__).resolve().parents[2]
artifacts = root / "experiments/exp005_external_rebench_edit_sft/artifacts"


def inspect(target):
    kind, version = target
    slug = "exp005-external-rebench-edit-sft-" + kind.replace("_", "-")
    api = KaggleApi()
    api.authenticate()
    row = {"kind": kind, "requested_version": version}
    with api.build_kaggle_client() as client:
        for method, cls in (
            ("get_kernel", ApiGetKernelRequest),
            ("get_kernel_session_status", ApiGetKernelSessionStatusRequest),
            ("list_kernel_session_output", ApiListKernelSessionOutputRequest),
        ):
            request = cls()
            request.user_name = "kentookumura"
            request.kernel_slug = slug
            if method == "list_kernel_session_output":
                request.page_size = 5
            try:
                response = getattr(client.kernels.kernels_api_client, method)(request)
                if method == "get_kernel":
                    if response.metadata.to_dict()["currentVersionNumber"] != version:
                        raise RuntimeError("Latest version changed during diagnosis")
                    source = response.blob.source
                    row[method] = {
                        "metadata": response.metadata.to_dict(),
                        "source_sha256": hashlib.sha256(source.encode()).hexdigest(),
                        "source_length": len(source),
                    }
                    if version is not None:
                        name = f"{kind}_v{version}_source_probe.ipynb"
                        (artifacts / name).write_text(source)
                        row[method]["saved_source"] = name
                elif method == "list_kernel_session_output":
                    row[method] = {
                        "files": [
                            {key: value for key, value in item.to_dict().items() if key != "url"}
                            for item in response.files
                        ],
                        "more_files": bool(response.next_page_token),
                        "saved_log_reference_present": bool(response.log),
                    }
                else:
                    row[method] = response.to_dict()
            except Exception as error:
                response = getattr(error, "response", None)
                row[method] = {
                    "error_type": type(error).__name__,
                    "http_status": response.status_code if response is not None else None,
                    "detail": re.sub(r"https?://\S+", "[URL omitted]", str(error))[:700],
                }
    return row


with ThreadPoolExecutor(max_workers=3) as pool:
    rows = list(pool.map(inspect, [("deps_worker_002", 4), ("deps_worker_001", 5)]))
report = {"checked_at_utc": datetime.now(UTC).isoformat(), "observations": rows}
if all("saved_source" in row.get("get_kernel", {}) for row in rows):
    source = [(artifacts / row["get_kernel"]["saved_source"]).read_text() for row in rows]
    report["worker_code_equal_except_identifier"] = (
        source[0].replace("deps_worker_002", "deps_worker_001") == source[1]
    )
    left, right = [row["get_kernel"]["metadata"] for row in rows]
    report["runtime_and_inputs_match_working_worker"] = {
        key: left.get(key) == right.get(key)
        for key in (
            "enableGpu",
            "enableTpu",
            "enableInternet",
            "dockerImage",
            "machineShape",
            "kernelDataSources",
            "competitionDataSources",
        )
    }
path = artifacts / "worker002_v4_nonlog_probe.json"
path.write_text(json.dumps(report, indent=2) + "\n")
print(json.dumps(report, indent=2))

sys.path.insert(0, str(root / ".agents/skills/kaggle-platform"))
from shared.mcp_client import mcp_list_tools, resolve_token  # noqa: E402

token = resolve_token()
if token:
    response = mcp_list_tools(token, timeout=25)
    selected = [
        item
        for item in response.get("result", {}).get("tools", [])
        if "notebook" in item["name"]
        and any(word in item["name"] for word in ("get", "list", "status"))
    ]
    result = {"api_token_available": True, "tools": selected, "error": response.get("error")}
else:
    result = {"api_token_available": False}
(artifacts / "worker002_v4_mcp_discovery.json").write_text(json.dumps(result, indent=2) + "\n")
print(json.dumps(result, indent=2))
