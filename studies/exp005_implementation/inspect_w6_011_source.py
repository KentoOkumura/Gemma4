"""Compare version-pinned output names with the saved manifest; download no bodies."""

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

from kaggle.api.kaggle_api_extended import KaggleApi
from kagglesdk.kernels.types.kernels_api_service import (
    ApiGetKernelRequest,
    ApiGetKernelSessionStatusRequest,
    ApiListKernelSessionOutputRequest,
)


def main():
    artifacts = (
        Path(__file__).resolve().parents[2]
        / "experiments/exp005_external_rebench_edit_sft/artifacts"
    )
    path = (
        artifacts
        / "kaggle_outputs/deps_worker_006-v11/artifacts/task_dependencies/input_manifest.json"
    )
    data = path.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest != "ff98ce500bc2bd22226f33a4ea5087c92cbba68722ce626ad98fecc48974468a":
        raise ValueError("Unexpected source manifest")
    manifest = json.loads(data)
    expected = {"artifacts/task_dependencies/" + name for name in manifest["files"]}
    expected.add("artifacts/task_dependencies/input_manifest.json")
    report = {
        "checked_at_utc": datetime.now(UTC).isoformat(),
        "source_manifest_sha256": digest,
        "source_processed_issues": manifest["processed_issues"],
        "downloaded_payload_bytes": 0,
        "jobs": [],
    }
    api = KaggleApi()
    api.authenticate()
    with api.build_kaggle_client() as client:
        service = client.kernels.kernels_api_client
        for kind, version in (("deps_worker_006", 11), ("deps_saved_w6_011", 2)):
            owner = "kentookumura"
            slug = "exp005-external-rebench-edit-sft-" + kind.replace("_", "-")
            row = {"kind": kind, "version": version, "kernel": f"{owner}/{slug}"}
            request = ApiGetKernelRequest()
            request.user_name, request.kernel_slug = owner, slug
            row["latest_version"] = service.get_kernel(request).metadata.current_version_number
            status = ApiGetKernelSessionStatusRequest()
            status.user_name, status.kernel_slug = owner, slug
            status.version_label = f"v{version}"
            row["status"] = service.get_kernel_session_status(status).to_dict()
            request = ApiListKernelSessionOutputRequest()
            request.user_name, request.kernel_slug = owner, slug
            request.version_label = f"v{version}"
            request.page_size = 200
            names = set()
            for page in range(50):
                response = service.list_kernel_session_output(request)
                row["pages"] = page + 1
                names.update(item.file_name for item in response.files or [])
                if not response.next_page_token:
                    row["listing_complete"] = True
                    break
                request.page_token = response.next_page_token
            else:
                raise RuntimeError("Output listing exceeded the bounded page limit")
            row.update(published_files=len(names))
            if kind == "deps_worker_006":
                row.update(
                    expected_files=len(expected),
                    missing_files=sorted(expected - names),
                    all_manifest_paths_published=expected <= names,
                )
            report["jobs"].append(row)
    output = artifacts / "checkpoint_w6_011_v2_source_inventory_20261018.json"
    output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
