"""Verify the accepted training wheels Dataset; download only its manifest."""

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

from kaggle.api.kaggle_api_extended import KaggleApi
from kagglesdk.datasets.types.dataset_api_service import ApiDownloadDatasetRequest, ApiGetDatasetMetadataRequest

ROOT = Path(__file__).resolve().parents[2]
ART = ROOT / "experiments/exp005_external_rebench_edit_sft/artifacts"
LOCAL = ART / "kaggle_outputs/build-v4/artifacts/training_wheels"
IDENTIFIER = "kentookumura/exp005-training-wheels"


def main():
    accepted = json.loads((ART / "dataset_registration_rest_repair2_20261020.json").read_text())
    assert accepted["outcome"] == "accepted"
    local_manifest = (LOCAL / "input_manifest.json").read_bytes()
    assert hashlib.sha256(local_manifest).hexdigest() == accepted["manifest_sha256"]
    receipt_path = ART / "kaggle_metadata/dataset-exp005-training-wheels.json"
    receipt = {"dataset": IDENTIFIER, "manifest_sha256": accepted["manifest_sha256"], "state": "accepted",
               "registration_transport": "kaggle_rest_v1", "registration_evidence": "artifacts/dataset_registration_rest_repair2_20261020.json"}
    receipt_path.write_text(json.dumps(receipt, indent=2) + "\n")
    api = KaggleApi()
    api.authenticate()
    report = {"checked_at": datetime.now(UTC).isoformat(), "dataset": IDENTIFIER,
              "local_manifest_sha256": accepted["manifest_sha256"]}
    rows = api.dataset_list(mine=True, search="exp005-training-wheels")
    row = next(row for row in rows if row and row.ref == IDENTIFIER)
    report.update(version=row.current_version_number, private=row.is_private, status=api.dataset_status(IDENTIFIER))
    assert row.is_private
    assert report["status"] == "ready", report["status"]
    versioned = IDENTIFIER + "/" + str(row.current_version_number)
    files = []
    token = None
    while True:
        listing = api.dataset_list_files(versioned, page_token=token, page_size=1000)
        if listing.error_message:
            raise RuntimeError("Dataset file listing failed")
        files.extend({"name": item.name, "bytes": item.total_bytes} for item in listing.dataset_files if item)
        token = listing.next_page_token
        if not token:
            break
    local_files = {p.name: p.stat().st_size for p in LOCAL.iterdir() if p.is_file() and p.name != "dataset-metadata.json"}
    remote_files = {item["name"]: item["bytes"] for item in files}
    report.update(file_count=len(files), all_file_names_and_sizes_match=local_files == remote_files)
    assert local_files == remote_files
    with api.build_kaggle_client() as client:
        request = ApiGetDatasetMetadataRequest()
        request.owner_slug, request.dataset_slug = IDENTIFIER.split("/")
        metadata = client.datasets.dataset_api_client.get_dataset_metadata(request)
        assert not metadata.error_message and metadata.info.is_private
        download = ApiDownloadDatasetRequest()
        download.owner_slug, download.dataset_slug = IDENTIFIER.split("/")
        download.dataset_version_number = row.current_version_number
        download.file_name = "input_manifest.json"
        response = client.datasets.dataset_api_client.download_dataset(download)
        chunks = []
        size = 0
        for chunk in response.iter_content(chunk_size=65536):
            size += len(chunk)
            if size > len(local_manifest) + 65536:
                response.close()
                raise RuntimeError("Manifest download exceeds expected small-file size")
            chunks.append(chunk)
        manifest = b"".join(chunks)
        response.close()
    report["remote_manifest_sha256"] = hashlib.sha256(manifest).hexdigest()
    assert manifest == local_manifest
    report["verified"] = True
    (ART / "dataset_registration_verification_20261020.json").write_text(json.dumps(report, indent=2) + "\n")
    receipt.update(state="ready", version=row.current_version_number, verified_file_count=len(files),
                   remote_manifest_sha256=report["remote_manifest_sha256"])
    receipt_path.write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps(report))


if __name__ == "__main__":
    main()
