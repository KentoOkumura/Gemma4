"""Record current Kaggle resources and immutable package availability for exp005."""

from __future__ import annotations

import json
import subprocess
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

import yaml
from kaggle.api.kaggle_api_extended import KaggleApi

ROOT = Path(__file__).resolve().parents[2]
EXPERIMENT = ROOT / "experiments/exp005_external_rebench_edit_sft"


def main():
    api = KaggleApi()
    api.authenticate()
    pages = api.competition_list_pages("gemma-4-developer-agent")
    content = [{"name": page.name, "content": page.content} for page in pages
               if "accelerator" in page.name.lower()]
    quota = subprocess.run(["uv", "run", "kaggle", "quota", "--format", "json"],
                           check=True, capture_output=True, text=True)
    config = yaml.safe_load((EXPERIMENT / "config.yaml").read_text())
    packages = {}
    for name, version in config["training"]["versions"].items():
        with urllib.request.urlopen(f"https://pypi.org/pypi/{name}/{version}/json", timeout=120) as response:
            metadata = json.load(response)
        compatible = [item for item in metadata["urls"]
                      if item["filename"].endswith(".whl")
                      and ("cp312" in item["filename"] or "py3-none-any" in item["filename"])
                      and ("x86_64" in item["filename"] or "py3-none-any" in item["filename"])]
        packages[name] = {"version": version, "cp312_linux_wheels": [
            {"filename": item["filename"], "sha256": item["digests"]["sha256"]}
            for item in compatible]}
    result = {"checked_at_utc": datetime.now(UTC).isoformat(), "gpu_guidance": content,
              "quota": json.loads(quota.stdout), "training_packages": packages}
    (EXPERIMENT / "artifacts/execution_preflight.json").write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
