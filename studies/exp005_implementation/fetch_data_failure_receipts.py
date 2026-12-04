"""Fetch a bounded sample of preserved receipts, with version and SHA checks."""

import hashlib
import json
import time
from datetime import UTC, datetime
from pathlib import Path

from kaggle.api.kaggle_api_extended import KaggleApi
from kagglesdk.kernels.types.kernels_api_service import (
    ApiDownloadKernelOutputRequest,
    ApiGetKernelRequest,
)

ART = Path("experiments/exp005_external_rebench_edit_sft/artifacts")
report = json.loads((ART / "data_v3_failure_assessment_20261020.json").read_text())
selected = []
for outcome, limit in (
    ("external_environment_install_failed", 5),
    ("No such file or directory", 2),
    ("unsafe_snapshot_member", 1),
    ("verified", 1),
):
    selected.extend([row for row in report["rows"] if outcome in row["outcome"]][:limit])
destination = ART / "data_v3_failure_receipts_20261020"
destination.mkdir(exist_ok=True)
api = KaggleApi()
api.authenticate()
versions = {}
records = []
with api.build_kaggle_client() as client:
    service = client.kernels.kernels_api_client
    for row in selected:
        kernel = row["saved_receipt"]["kernel"]
        owner, slug = kernel.split("/")
        if kernel not in versions:
            request = ApiGetKernelRequest()
            request.user_name, request.kernel_slug = owner, slug
            versions[kernel] = service.get_kernel(request).metadata.to_dict()["currentVersionNumber"]
        request = ApiDownloadKernelOutputRequest()
        request.owner_slug, request.kernel_slug = owner, slug
        request.version_number = versions[kernel]
        request.file_path = f"artifacts/checkpoint/dependency_receipts/{row['instance_id']}.json"
        response = service.download_kernel_output(request)
        try:
            chunks, size = [], 0
            for chunk in response.iter_content(chunk_size=65536):
                size += len(chunk)
                if size > 1_000_000:
                    raise ValueError("Receipt exceeds the bounded metadata size")
                chunks.append(chunk)
            data = b"".join(chunks)
        finally:
            response.close()
        actual = hashlib.sha256(data).hexdigest()
        assert actual == row["saved_receipt"]["sha256"], "Receipt SHA differs from saved manifest"
        receipt = json.loads(data)
        path = destination / f"{row['instance_id']}.json"
        path.write_bytes(data)
        record = {
            "instance_id": row["instance_id"],
            "current_outcome": row["outcome"],
            "kernel": kernel,
            "version": versions[kernel],
            "file": str(path),
            "sha256": actual,
            "ready": receipt["ready"],
            "reason": receipt.get("reason"),
            "stderr_tail": (receipt.get("stderr") or "")[-1800:],
            "wheel_names": [Path(name).name for name in receipt.get("files", {})],
        }
        records.append(record)
        print(json.dumps({key: value for key, value in record.items() if key != "wheel_names"}),
              flush=True)
        time.sleep(0.75)
(ART / "data_v3_failure_receipt_review_20261020.json").write_text(
    json.dumps({"at": datetime.now(UTC).isoformat(), "records": records}, indent=2) + "\n"
)
