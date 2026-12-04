"""Read bounded, version-pinned output inventories without downloading any bodies."""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

from kaggle.api.kaggle_api_extended import KaggleApi
from kagglesdk.kernels.types.kernels_api_service import (
    ApiGetKernelRequest,
    ApiGetKernelSessionStatusRequest,
    ApiListKernelSessionOutputRequest,
)


def session_status(response):
    """Keep SDK enum zero (QUEUED), which its dictionary serializer omits."""
    result = response.to_dict()
    status = getattr(response, "status", None)
    if "status" not in result and getattr(status, "name", None):
        result["status"] = status.name
    return result


def inspect(job):
    owner, slug = job["kernel"].split("/")
    row = {key: job[key] for key in ("kind", "kernel", "version")}
    api = KaggleApi()
    api.authenticate()
    with api.build_kaggle_client() as client:
        service = client.kernels.kernels_api_client
        for method, cls in (
            ("get_kernel", ApiGetKernelRequest),
            ("get_kernel_session_status", ApiGetKernelSessionStatusRequest),
            ("list_kernel_session_output", ApiListKernelSessionOutputRequest),
        ):
            request = cls()
            request.user_name, request.kernel_slug = owner, slug
            if method != "get_kernel":
                request.version_label = f"v{job['version']}"
            if method == "list_kernel_session_output":
                request.page_size = 20
            try:
                response = getattr(service, method)(request)
                if method == "get_kernel":
                    row["latest_version"] = response.metadata.to_dict()["currentVersionNumber"]
                    row["matches_latest_version"] = row["latest_version"] == job["version"]
                elif method == "get_kernel_session_status":
                    row["version_status"] = session_status(response)
                else:
                    row["output_inventory"] = {
                        "files": [
                            {key: value for key, value in item.to_dict().items() if key != "url"}
                            for item in response.files or []
                        ],
                        "has_more": bool(response.next_page_token),
                        "saved_log_reference_present": bool(response.log),
                    }
            except Exception as error:
                response = getattr(error, "response", None)
                row[method + "_error"] = {
                    "type": type(error).__name__,
                    "http_status": response.status_code if response is not None else None,
                }
    return row


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--observation", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    observation = json.loads(args.observation.read_text())
    jobs = [job for job in observation["jobs"] if job["remote_status"] == "RUNNING"]
    with ThreadPoolExecutor(max_workers=3) as pool:
        rows = list(pool.map(inspect, jobs))
    report = {"checked_at_utc": datetime.now(UTC).isoformat(), "observations": rows}
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
