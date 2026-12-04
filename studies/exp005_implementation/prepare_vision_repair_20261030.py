"""Download and inspect pinned small binary wheels; never install Torch locally."""

import hashlib
import json
import shutil
import subprocess
import urllib.request
import zipfile
from email.parser import BytesParser
from pathlib import Path

EXP = Path("experiments/exp005_external_rebench_edit_sft")
OUT = EXP / "artifacts/vision_compatibility_review_20261030"
DATASET = OUT / "dataset"


def main():
    DATASET.mkdir(exist_ok=True)
    for name in ("training.py", "config.yaml", f"{EXP.name}_train.py", f"{EXP.name}_train.ipynb"):
        dest = OUT / ("before_" + name)
        if not dest.exists():
            shutil.copyfile(EXP / name, dest)
    entries = {}
    for name in ("torchvision", "torchaudio", "transformers"):
        data = json.loads((OUT / f"{name}_pypi.json").read_text())
        wheels = [x for x in data["urls"] if x["filename"].endswith(".whl") and (
            "cp312-cp312-manylinux" in x["filename"] and "x86_64" in x["filename"]
            or "py3-none-any" in x["filename"])]
        assert len(wheels) == 1
        wheel = wheels[0]
        assert not wheel["yanked"] and wheel["size"] < 16_000_000
        path = (OUT if name == "transformers" else DATASET) / wheel["filename"]
        if not path.exists():
            with urllib.request.urlopen(wheel["url"], timeout=60) as response:
                path.write_bytes(response.read(16_000_001))
        assert path.stat().st_size == wheel["size"]
        assert hashlib.sha256(path.read_bytes()).hexdigest() == wheel["digests"]["sha256"]
        with zipfile.ZipFile(path) as archive:
            member = next(n for n in archive.namelist() if n.endswith(".dist-info/METADATA"))
            package = BytesParser().parsebytes(archive.read(member))
            for member in archive.namelist():
                if name == "transformers" and member in (
                    "transformers/models/gemma4/modeling_gemma4.py", "transformers/audio_utils.py",
                    "transformers/models/gemma4/configuration_gemma4.py", "transformers/image_utils.py"):
                    (OUT / Path(member).name).write_bytes(archive.read(member))
                if name != "transformers" and (member.endswith(".so") or member.endswith("version.py")):
                    dest = OUT / "binary_review" / member
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(archive.read(member))
                    if member.endswith(".so"):
                        result = subprocess.run(["readelf", "-d", str(dest)], capture_output=True, text=True, check=True)
                        dest.with_suffix(".dynamic.txt").write_text(result.stdout)
        entries[name] = dict(version=package["Version"], file=wheel["filename"],
                             sha256=wheel["digests"]["sha256"], bytes=wheel["size"], url=wheel["url"],
                             requires_dist=package.get_all("Requires-Dist", []))
    (OUT / "evidence.json").write_text(json.dumps(entries, indent=2) + "\n")
    print(json.dumps(entries))


if __name__ == "__main__":
    main()
