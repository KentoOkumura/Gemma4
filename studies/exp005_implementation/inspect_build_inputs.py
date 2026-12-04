from __future__ import annotations

import json
import urllib.request
from pathlib import Path


def main():
    for source in ("/tmp/exp005-nvcc-130.json",):
        metadata = json.loads(Path(source).read_text())
        print(json.dumps({"package": metadata["info"]["name"], "version": metadata["info"]["version"],
            "summary": metadata["info"]["summary"], "requires": metadata["info"]["requires_dist"],
            "wheels": [{"filename": row["filename"], "size": row["size"], "url": row["url"]}
                       for row in metadata["urls"] if "x86_64" in row["filename"]]}))
    with urllib.request.urlopen("https://pypi.org/pypi/nvidia-cuda-runtime/json", timeout=120) as response:
        metadata = json.load(response)
    print(json.dumps({"package": metadata["info"]["name"], "version": metadata["info"]["version"]}))
    for name in ("nvidia-nvvm", "nvidia-cuda-crt"):
        with urllib.request.urlopen(f"https://pypi.org/pypi/{name}/json", timeout=120) as response:
            metadata = json.load(response)
        print(json.dumps({"package": name, "cuda_13_0_versions": [
            version for version in metadata["releases"] if version.startswith("13.0.")]}))


if __name__ == "__main__":
    main()
