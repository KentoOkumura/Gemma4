"""Private Dataset creation with explicit acknowledgement and bounded errors.

REST request schema: Kaggle/kaggle-cli, tag 1.6.3, DatasetNewRequest.
The locked CLI still supplies resumable file uploads and authentication.
"""

from __future__ import annotations

import json
from pathlib import Path

CREATE_URL = "https://www.kaggle.com/api/v1/datasets/create/new"


def acknowledged_response(response):
    """Never infer acceptance from HTTP 200 or an empty/malformed response."""
    response.raise_for_status()
    try:
        result = response.json()
    except ValueError as error:
        raise RuntimeError(
            f"Dataset creation was not acknowledged: HTTP {response.status_code}, "
            f"response bytes={len(response.content)}. Check remote state before retrying."
        ) from error
    if not isinstance(result, dict) or str(result.get("status", "")).lower() != "ok":
        raise RuntimeError("Dataset creation was not acknowledged with status=ok")
    if result.get("error") or result.get("hasError"):
        raise RuntimeError("Dataset creation returned an error despite status=ok")
    return result


def create_private_dataset(api, directory):
    """Register one private Dataset without automatic create-request retries."""
    from kaggle.api.kaggle_api_extended import ResumableUploadContext
    from kagglesdk.blobs.types.blob_api_service import ApiBlobType
    from kagglesdk.datasets.types.dataset_api_service import ApiCreateDatasetRequest

    directory = Path(directory)
    metadata = json.loads((directory / "dataset-metadata.json").read_text())
    owner, slug = metadata["id"].split("/")
    request = ApiCreateDatasetRequest()
    with ResumableUploadContext() as upload_context:
        api.upload_files(
            request,
            metadata.get("resources"),
            str(directory),
            ApiBlobType.DATASET,
            upload_context,
            quiet=True,
            dir_mode="tar",
        )
        payload = {
            "ownerSlug": owner,
            "slug": slug,
            "title": metadata["title"],
            "licenseName": metadata["licenses"][0]["name"],
            "isPrivate": True,
            "convertToCsv": False,
            "files": [file.to_dict() for file in request.files],
        }
        with api.build_kaggle_client() as client:
            response = client.http_client()._session.post(
                CREATE_URL, json=payload, timeout=(30, 120), allow_redirects=False
            )
        return acknowledged_response(response)
