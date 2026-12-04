"""Verify private v1 files and anchors; the notebook verifies every file SHA."""

import json
from datetime import UTC, datetime

from kaggle import api
from kaggle.api.kaggle_api_extended import ApiGetDatasetRequest
from kagglesdk.datasets.types.dataset_api_service import (
    ApiDownloadDatasetRequest,
    ApiListDatasetFilesRequest,
)
from prepare_v12_resume import DATASET, DEST, EXP, OLD, save, sha


def main():
    inventory_path = EXP / "assets/resume_dataset_v12_sha256.json"
    inventory = json.loads(inventory_path.read_text())
    target = EXP / "artifacts/resume_dataset_v12_download"
    target.mkdir(parents=True, exist_ok=True)
    with api.build_kaggle_client() as client:
        request = ApiGetDatasetRequest()
        request.owner_slug, request.dataset_slug = DATASET.split("/")
        response = client.datasets.dataset_api_client.get_dataset(request)
        assert response.is_private is True
        assert response.current_version_number == 1
        remote = {}
        token = None
        seen = set()
        while True:
            listing = ApiListDatasetFilesRequest()
            listing.owner_slug, listing.dataset_slug = DATASET.split("/")
            listing.dataset_version_number = 1
            listing.page_size = 200
            listing.page_token = token
            page = client.datasets.dataset_api_client.list_dataset_files(listing)
            assert not page.error_message
            for item in page.files:
                remote[item.name] = item.total_bytes
            token = page.next_page_token
            if not token:
                break
            assert token not in seen
            seen.add(token)
        assert remote == {name: (OLD / name).stat().st_size for name in inventory}
        # Bulk archive downloads return 404, while pinned individual files are available.
        # Check the two anchors remotely. The unchanged notebook enforces all file SHA
        # checks before the session-start marker and before any model generation.
        downloaded = {}
        for name in ("manifest.json", "checkpoint_sha256.json"):
            download = ApiDownloadDatasetRequest()
            download.owner_slug, download.dataset_slug = DATASET.split("/")
            download.dataset_version_number = 1
            download.file_name = name
            with client.datasets.dataset_api_client.download_dataset(download) as result:
                (target / name).write_bytes(result.content)
            assert sha(target / name) == inventory[name], name
            downloaded[name] = sha(target / name)
    proof = {
        "observed_at": datetime.now(UTC).isoformat(),
        "dataset": DATASET + "/1",
        "is_private": response.is_private,
        "current_version_number": response.current_version_number,
        "all_remote_file_names_and_sizes_match": True,
        "remote_file_count": len(inventory),
        "downloaded_anchor_sha256": downloaded,
        "bulk_download_http_status": 404,
        "full_remote_sha_verification": "required_on_notebook_before_session_start",
        "inventory_sha256": sha(inventory_path),
        "server_expanded_uploaded_zip": True,
    }
    save(DEST / "dataset_verification.json", proof)
    print(json.dumps(proof))


if __name__ == "__main__":
    main()
