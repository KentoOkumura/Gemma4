"""Create one private input and byte-verify its small files; no notebook dispatch."""

import hashlib
import json

import run_training_20261030 as first
from dataset_registration import create_private_dataset
from kaggle.api.kaggle_api_extended import KaggleApi
from kagglesdk.datasets.types.dataset_api_service import ApiDownloadDatasetRequest

OUT = first.ART / "vision_compatibility_review_20261030"
DIRECTORY = OUT / "dataset"
REPORT = OUT / "registration.json"
IDENTIFIER = "kentookumura/exp005-training-vision-wheels"


def main():
    evidence = first.load(OUT / "evidence.json")
    expected = {evidence[n]["file"]: evidence[n] for n in ("torchvision", "torchaudio")}
    for name, info in expected.items():
        assert first.sha(DIRECTORY / name) == info["sha256"]
        assert (DIRECTORY / name).stat().st_size == info["bytes"]
    old_metadata = first.load(DIRECTORY / "dataset-metadata.json") if (DIRECTORY / "dataset-metadata.json").exists() else {}
    first.execution.save(DIRECTORY / "dataset-metadata.json", {
        "id": IDENTIFIER, "title": "Exp005 training vision CUDA 13 wheels",
        "licenses": [{"name": "other"}],
        "description": "Official PyTorch wheels from PyPI, unmodified. Original licenses retained inside wheels. Fixed torchvision 0.28.0 for torch 2.13.0; torchaudio 2.11.0."
    })
    assert {p.name for p in DIRECTORY.iterdir()} == set(expected) | {"dataset-metadata.json"}
    report = first.load(REPORT) if REPORT.exists() else dict(
        dataset=IDENTIFIER, create_calls=0,
        authorization="2026-10-30 user requested torchvision dependency repair and one retry",
    )
    api = KaggleApi()
    api.authenticate()
    rows = first.read_with_deadline(lambda: api.dataset_list(mine=True, search=IDENTIFIER.split("/")[1]), 60)
    exists = any(r and r.ref == IDENTIFIER for r in rows)
    if not exists and not report.get("accepted"):
        if report["create_calls"]:
            inspection = first.load(OUT / "remote_inspection.json")
            assert report["create_calls"] == 1 and len(old_metadata.get("title", "")) > 50
            assert inspection["matches"] == [] and inspection["http_status"] in {403, 404}
            report["metadata_correction"] = dict(
                previous_title=old_metadata["title"],
                reason="Previous title exceeded Kaggle's 50-character limit; own Dataset listing is empty. Reuse the same unique slug, never create a second Dataset or version.",
                remote_inspection=inspection,
            )
        report.update(create_calls=report["create_calls"] + 1, started_at_jst=first.now())
        first.execution.save(REPORT, report)
        result = first.read_with_deadline(lambda: create_private_dataset(api, DIRECTORY), 180)
        report.update(accepted=result["status"].lower() == "ok")
        first.execution.save(REPORT, report)
    status = first.read_with_deadline(lambda: api.dataset_status(IDENTIFIER), 60)
    report.update(status=status)
    first.execution.save(REPORT, report)
    if status != "ready":
        print(json.dumps(dict(dataset=IDENTIFIER, status=status)))
        return
    row = next(r for r in api.dataset_list(mine=True, search=IDENTIFIER.split("/")[1]) if r and r.ref == IDENTIFIER)
    assert row.is_private and row.current_version_number == 1
    listing = first.read_with_deadline(lambda: api.dataset_list_files(IDENTIFIER + "/1", page_size=100), 60)
    assert not listing.error_message and not listing.next_page_token
    assert {p.name: p.total_bytes for p in listing.dataset_files if p} == {n: x["bytes"] for n, x in expected.items()}
    checked = {}
    with api.build_kaggle_client() as client:
        for name, info in expected.items():
            request = ApiDownloadDatasetRequest()
            request.owner_slug, request.dataset_slug = IDENTIFIER.split("/")
            request.dataset_version_number, request.file_name = 1, name
            response = first.read_with_deadline(lambda: client.datasets.dataset_api_client.download_dataset(request), 60)
            digest, size = hashlib.sha256(), 0
            try:
                response.raise_for_status()
                for chunk in response.iter_content(65536):
                    size += len(chunk)
                    assert size <= info["bytes"]
                    digest.update(chunk)
            finally:
                response.close()
            assert size == info["bytes"] and digest.hexdigest() == info["sha256"]
            checked[name] = dict(bytes=size, sha256=digest.hexdigest())
    report.update(ready=True, private=True, version=1, files=checked, verified_at_jst=first.now())
    first.execution.save(REPORT, report)
    print(json.dumps(dict(dataset=IDENTIFIER, ready=True, private=True, version=1, verified_files=len(checked))))


if __name__ == "__main__":
    main()
