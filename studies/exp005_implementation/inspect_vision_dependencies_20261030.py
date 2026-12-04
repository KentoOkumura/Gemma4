"""Inspect official package metadata without installing or running training."""

import json
import urllib.request
from pathlib import Path

OUT = Path("experiments/exp005_external_rebench_edit_sft/artifacts/vision_compatibility_review_20261030")


def main():
    OUT.mkdir(exist_ok=True)
    for name, version in (("torchvision", "0.28.0"), ("torchaudio", "2.11.0"), ("transformers", "5.18.0")):
        url = f"https://pypi.org/pypi/{name}/{version}/json"
        with urllib.request.urlopen(url, timeout=45) as response:
            data = json.load(response)
        (OUT / f"{name}_pypi.json").write_text(json.dumps(data, indent=2) + "\n")
        wheels = [x for x in data["urls"] if x["filename"].endswith(".whl") and (
            "cp312-cp312-manylinux" in x["filename"] and "x86_64" in x["filename"]
            or "py3-none-any" in x["filename"]
        )]
        print(json.dumps(dict(name=name, version=data["info"]["version"],
                             requirements=data["info"]["requires_dist"],
                             wheels=[{k: x[k] for k in ("filename", "size", "digests", "url", "yanked")} for x in wheels])))


if __name__ == "__main__":
    main()
