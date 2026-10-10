"""Download a graph/embedding pair and small official environment/config examples."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from kaggle.api.kaggle_api_extended import KaggleApi

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
SLUG = "gemma-4-developer-agent"


def main() -> None:
    tasks = [json.loads(line) for line in (ROOT / "data/raw/tasks.jsonl").read_text().splitlines()]
    task = next(t for t in tasks if t["instance_id"] == "requests_7205")
    stem = f"{task['repo'].split('/')[-1]}_{task['base_commit']}"
    inventory = json.loads(
        (ROOT / "docs/official/archive/host-data-20261010/files.json").read_text()
    )["files"]
    by_name = {f["name"]: f for f in inventory}
    names = [f"graphs/{stem}.json", f"embeddings/{stem}.npz"] + [
        f["name"]
        for f in inventory
        if f["name"].startswith(("docker/", "sandbox/", "sample_submission/"))
        and not f["name"].endswith(".safetensors")
    ]
    api = KaggleApi()
    api.authenticate()
    evidence = []
    for name in names:
        target = ROOT / "data/raw" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            api.competition_download_file(SLUG, name, path=str(target.parent), quiet=True)
        if not target.is_file() or target.stat().st_size != by_name[name]["size_bytes"]:
            raise RuntimeError(f"Download missing or size mismatch: {name}")
        evidence.append(
            {
                "name": name,
                "size_bytes": target.stat().st_size,
                "sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
            }
        )
        print(name, target.stat().st_size, flush=True)
    (HERE / "downloads.json").write_text(json.dumps(evidence, indent=2) + "\n")


if __name__ == "__main__":
    main()
