"""Freeze the official small JSON-LD vocabulary for offline test replay."""

import hashlib
import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

EXP = Path(__file__).resolve().parents[2] / "experiments/exp005_external_rebench_edit_sft"
DEST = EXP / "assets/hydrus_vocabulary_20261029"
URL = "https://www.w3.org/ns/hydra/core"


def main():
    assert not (DEST / "manifest.json").exists(), "Keep the immutable fetched vocabulary"
    with requests.get(URL, headers={"Accept": "application/ld+json, application/json;q=0.9"},
                      timeout=(10, 40), stream=True) as response:
        response.raise_for_status()
        data = bytearray()
        for chunk in response.iter_content(65536):
            data.extend(chunk)
            if len(data) > 250000:
                raise ValueError("Vocabulary exceeds small input limit")
        content = json.loads(data)
        assert isinstance(content, dict) and "@context" in content
        manifest = {
            "fetched_at_jst": datetime.now(ZoneInfo("Asia/Tokyo")).isoformat(),
            "sources": {URL: {"file": "hydra-core.jsonld", "sha256": hashlib.sha256(data).hexdigest(),
                              "document_url": response.url,
                              "content_type": response.headers.get("content-type"),
                              "etag": response.headers.get("etag"),
                              "last_modified": response.headers.get("last-modified")}},
            "source_documentation": "https://github.com/digitalbazaar/pyld#document-loader",
        }
    DEST.mkdir(parents=True, exist_ok=True)
    (DEST / "hydra-core.jsonld").write_bytes(data)
    (DEST / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps({"bytes": len(data), "manifest": manifest, "context": content["@context"]}))


if __name__ == "__main__":
    main()
