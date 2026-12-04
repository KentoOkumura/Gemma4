"""Inspect public API response field names and session IDs without exposing source/auth."""

import json
from pathlib import Path

from kaggle.api.kaggle_api_extended import KaggleApi
from kagglesdk.kernels.types.kernels_api_service import (
    ApiGetKernelRequest,
    ApiGetKernelSessionStatusRequest,
)

api = KaggleApi()
api.authenticate()
rows = []
for suffix in ("deps-worker-002", "deps-saved-w1-002"):
    kernel = "exp005-external-rebench-edit-sft-" + suffix
    for method, cls in (
        ("get_kernel", ApiGetKernelRequest),
        ("get_kernel_session_status", ApiGetKernelSessionStatusRequest),
    ):
        row = {"kernel": "kentookumura/" + kernel, "method": method}

        def inspect(response, row=row):
            body = response.json()
            row["root_fields"] = list(body)
            row["object_fields"] = {
                key: list(value) for key, value in body.items() if isinstance(value, dict)
            }
            row["session_fields"] = {
                key: value
                for key, value in body.items()
                if "session" in key.lower() and isinstance(value, (int, str))
            }

        with api.build_kaggle_client() as client:
            client._http_client._response_processor = inspect
            request = cls()
            request.user_name, request.kernel_slug = "kentookumura", kernel
            getattr(client.kernels.kernels_api_client, method)(request)
        rows.append(row)
path = (
    Path(__file__).resolve().parents[2]
    / "experiments/exp005_external_rebench_edit_sft/artifacts/session_identifier_probe.json"
)
path.write_text(json.dumps(rows, indent=2) + "\n")
print(json.dumps(rows, indent=2))
