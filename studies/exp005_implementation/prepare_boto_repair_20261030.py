"""Fetch small official wheels and inspect metadata; no training or dispatch."""

import hashlib
import json
import shutil
import urllib.request
import zipfile
from datetime import datetime
from email.parser import BytesParser
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp005_external_rebench_edit_sft"
ART = EXP / "artifacts"
OUT = ART / "boto_compatibility_review_20261030"
ASSETS = EXP / "assets/training_dependency_supplement"


def main():
    OUT.mkdir(exist_ok=True)
    ASSETS.mkdir(exist_ok=True)
    for name in ("training.py", "config.yaml", f"{EXP.name}_train.py", f"{EXP.name}_train.ipynb"):
        dest = OUT / ("before_" + name)
        if not dest.exists():
            shutil.copyfile(EXP / name, dest)
    wheels = {}
    for name, version in (("boto3", "1.41.5"), ("s3transfer", "0.15.0")):
        url = f"https://pypi.org/pypi/{name}/{version}/json"
        with urllib.request.urlopen(url, timeout=60) as response:
            metadata = json.load(response)
        wheel = next(x for x in metadata["urls"] if x["filename"].endswith("-py3-none-any.whl"))
        assert not wheel["yanked"] and wheel["size"] < 200_000
        with urllib.request.urlopen(wheel["url"], timeout=60) as response:
            raw = response.read(200_001)
        assert len(raw) == wheel["size"]
        assert hashlib.sha256(raw).hexdigest() == wheel["digests"]["sha256"]
        path = ASSETS / wheel["filename"]
        path.write_bytes(raw)
        with zipfile.ZipFile(path) as archive:
            member = next(n for n in archive.namelist() if n.endswith(".dist-info/METADATA"))
            package = BytesParser().parsebytes(archive.read(member))
        assert package["Name"] == name and package["Version"] == version
        wheels[name] = dict(
            version=version,
            file=str(path.relative_to(EXP)),
            sha256=wheel["digests"]["sha256"],
            bytes=len(raw),
            metadata_url=url,
            url=wheel["url"],
            requires_dist=package.get_all("Requires-Dist", []),
        )
    evidence = dict(
        checked_at_jst=datetime.now(ZoneInfo("Asia/Tokyo")).isoformat(),
        wheels=wheels,
        required_versions={"boto3": "1.41.5", "s3transfer": "0.15.0", "botocore": "1.41.5"},
        original_manifest_sha256=hashlib.sha256(
            (ART / "training_wheels_manifest_20261030.json").read_bytes()
        ).hexdigest(),
    )
    (OUT / "evidence.json").write_text(json.dumps(evidence, indent=2) + "\n")
    print(json.dumps(evidence))


if __name__ == "__main__":
    main()
