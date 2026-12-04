"""Inspect URL hostnames without exposing signed paths or query parameters."""

import hashlib
import json
from collections import Counter
from urllib.parse import urlsplit

import requests
from prepare_comparison_preservation_20261101 import DIRECTORY

catalog = json.loads((DIRECTORY / "catalog.json").read_text())
print(
    json.dumps(
        dict(
            hosts=Counter(urlsplit(url).hostname for url in catalog.values()),
            schemes=Counter(urlsplit(url).scheme for url in catalog.values()),
        )
    )
)

# Re-read only the existing small manifest; never task traces or weights.
try:
    with requests.get(
        catalog["comparison_manifest.json"], stream=True, timeout=(20, 60)
    ) as response:
        if response.status_code != 200:
            raise RuntimeError(f"Manifest HTTP {response.status_code}")
        raw = bytearray()
        for chunk in response.iter_content(65536):
            raw.extend(chunk)
            if len(raw) > 2 * 1024**2:
                raise ValueError("Manifest exceeds small-evidence bound")
except requests.RequestException as error:
    raise RuntimeError(type(error).__name__) from None
expected = json.loads((DIRECTORY / "plan.json").read_text())["manifest_sha256"]
assert hashlib.sha256(raw).hexdigest() == expected
print(json.dumps(dict(small_manifest_transport_verified=True, bytes=len(raw), sha256=expected)))
