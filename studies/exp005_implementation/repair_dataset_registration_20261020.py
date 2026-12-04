"""Exercise Kaggle's documented REST create route once, retaining safe evidence."""

import fcntl
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

from kaggle.api.kaggle_api_extended import KaggleApi, ResumableUploadContext
from kagglesdk.blobs.types.blob_api_service import ApiBlobType
from kagglesdk.datasets.types.dataset_api_service import ApiCreateDatasetRequest

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp005_external_rebench_edit_sft"
ART = EXP / "artifacts"
DIRECTORY = ART / "kaggle_outputs/build-v4/artifacts/training_wheels"
REPORT = ART / "dataset_registration_rest_repair2_20261020.json"


def main():
    report = {"started_at": datetime.now(UTC).isoformat(), "create_calls": 0,
              "authorization": "User explicitly requested registration repair and stopping monitoring.",
              "endpoint": "https://www.kaggle.com/api/v1/datasets/create/new"}

    def save():
        REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")

    with (ART / "execution.lock").open("a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        metadata = json.loads((DIRECTORY / "dataset-metadata.json").read_text())
        owner, slug = metadata["id"].split("/")
        report["dataset"] = metadata["id"]
        report["manifest_sha256"] = hashlib.sha256((DIRECTORY / "input_manifest.json").read_bytes()).hexdigest()
        api = KaggleApi()
        api.authenticate()
        api.with_retry = lambda method: method
        try:
            rows = api.dataset_list(mine=True, search=slug)
            if any(row and row.ref == metadata["id"] for row in rows):
                report["outcome"] = "already_exists_requires_verification"
                return
            request = ApiCreateDatasetRequest()
            with ResumableUploadContext() as upload_context:
                api.upload_files(request, None, str(DIRECTORY), ApiBlobType.DATASET,
                                 upload_context, quiet=True, dir_mode="tar")
                payload = {"ownerSlug": owner, "slug": slug, "title": metadata["title"],
                           "licenseName": metadata["licenses"][0]["name"], "isPrivate": True,
                           "convertToCsv": False,
                           "files": [file.to_dict() for file in request.files]}
                report["file_count"] = len(request.files)
                report["request_bytes"] = len(json.dumps(payload).encode())
                save()
                with api.build_kaggle_client() as client:
                    session = client.http_client()._session
                    report["create_calls"] = 1
                    save()
                    response = session.post(report["endpoint"], json=payload,
                                            timeout=(30, 120), allow_redirects=False)
                report.update(http_status=response.status_code,
                              content_type=response.headers.get("Content-Type"),
                              response_bytes=len(response.content),
                              response_sha256=hashlib.sha256(response.content).hexdigest())
                if not response.content:
                    raise RuntimeError("Empty registration response")
                body = response.json()
                report["response_keys"] = sorted(body)
                report["result"] = {key: body[key] for key in ("status", "url", "error", "message", "code") if key in body}
                response.raise_for_status()
                if str(body.get("status", "")).lower() != "ok":
                    raise RuntimeError("Dataset create did not return an explicit ok")
                report["outcome"] = "accepted"
        except Exception as error:
            report["outcome"] = "failed"
            report["exception_type"] = type(error).__name__
            report["exception_detail"] = str(error)[:500] if isinstance(error, (AttributeError, RuntimeError)) else None
        finally:
            report["finished_at"] = datetime.now(UTC).isoformat()
            save()
    print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()
