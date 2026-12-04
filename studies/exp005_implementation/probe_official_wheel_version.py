"""Inspect the historical public download headers without downloading wheel bodies."""

import json
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

import requests

name = "vllm-0.19.1-cp38-abi3-manylinux_2_31_x86_64.whl"
url = "https://www.kaggle.com/api/v1/datasets/download/metric/gemma-4-developer-agent-wheelhouse/" + name
with requests.get(url, params={"datasetVersionNumber": 29}, stream=True, timeout=60) as response:
    report = {
        "at": datetime.now(UTC).isoformat(),
        "version": 29,
        "file": name,
        "status": response.status_code,
        "content_type": response.headers.get("Content-Type"),
        "content_length": response.headers.get("Content-Length"),
        "final_host": urlsplit(response.url).hostname,
        "downloaded_body_bytes": 0,
    }
output = Path("experiments/exp005_external_rebench_edit_sft/artifacts/official_wheel_v29_probe.json")
output.write_text(json.dumps(report, indent=2) + "\n")
print(json.dumps(report, indent=2))
