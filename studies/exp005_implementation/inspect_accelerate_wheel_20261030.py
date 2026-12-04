"""Read only the small pinned Accelerate wheel; never install packages or run training."""

import hashlib
import io
import json
import zipfile
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from kaggle.api.kaggle_api_extended import KaggleApi
from kagglesdk.datasets.types.dataset_api_service import ApiDownloadDatasetRequest

ROOT = Path(__file__).resolve().parents[2]
ART = ROOT / "experiments/exp005_external_rebench_edit_sft/artifacts"
OUT = ART / "accelerate_import_review_20261030"
NAME = "accelerate-1.15.0-py3-none-any.whl"


def main():
    OUT.mkdir(exist_ok=True)
    expected = json.loads((ART / "training_wheels_manifest_20261030.json").read_text())["files"][
        NAME
    ]
    wheel = OUT / NAME
    if not wheel.exists():
        api = KaggleApi()
        api.authenticate()
        with api.build_kaggle_client() as client:
            request = ApiDownloadDatasetRequest()
            request.owner_slug = "kentookumura"
            request.dataset_slug = "exp005-training-wheels"
            request.dataset_version_number = 1
            request.file_name = NAME
            response = client.datasets.dataset_api_client.download_dataset(request)
            raw = bytearray()
            try:
                for chunk in response.iter_content(chunk_size=65536):
                    raw.extend(chunk)
                    if len(raw) > 4_000_000:
                        raise ValueError("Small-wheel read limit exceeded")
            finally:
                response.close()
        assert hashlib.sha256(raw).hexdigest() == expected
        wheel.write_bytes(raw)
    raw = wheel.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == expected
    sources = {}
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        for name in (
            "accelerate/__init__.py",
            "accelerate/accelerator.py",
            "accelerate/big_modeling.py",
            "accelerate/hooks.py",
            "accelerate/utils/__init__.py",
            "accelerate/utils/bnb.py",
        ):
            content = archive.read(name)
            path = OUT / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
            sources[name] = hashlib.sha256(content).hexdigest()
    report = dict(
        checked_at_jst=datetime.now(ZoneInfo("Asia/Tokyo")).isoformat(),
        dataset="kentookumura/exp005-training-wheels",
        version=1,
        wheel=NAME,
        wheel_sha256=expected,
        bytes=len(raw),
        files=sources,
        installed=False,
        training_executed=False,
    )
    (OUT / "evidence.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report))


if __name__ == "__main__":
    main()
