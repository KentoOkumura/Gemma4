"""Audit every known exp005 Notebook without downloading output artifacts."""

import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

from kaggle.api.kaggle_api_extended import KaggleApi

experiment = Path(__file__).resolve().parents[2] / "experiments/exp005_external_rebench_edit_sft"
artifacts = experiment / "artifacts"
metrics = json.loads((experiment / "metrics.json").read_text())
sources = [experiment / "metrics.json", experiment / "config.yaml", experiment / "SESSION_NOTES.md"]
sources.extend(artifacts.glob("kaggle_metadata/*/kernel-metadata.json"))
sources.extend((experiment / "kaggle").glob("*/kernel-metadata.json"))
refs = set()
for path in sources:
    refs.update(
        re.findall(r"kentookumura/exp005-external-rebench-edit-sft[-a-z0-9]+", path.read_text())
    )
api = KaggleApi()
api.authenticate()
listed = []
list_error = None
try:
    token = None
    while True:
        response = api.kernels_list_with_response(
            mine=True, search="exp005", page_size=100, page_token=token
        )
        for item in response.kernels or []:
            reference = getattr(item, "ref", "")
            if reference.startswith("kentookumura/exp005-external-rebench-edit-sft-"):
                refs.add(reference)
                listed.append(reference)
        token = response.next_page_token
        if not token:
            break
except Exception as error:
    list_error = type(error).__name__

known = {}
for kind, versions in metrics["evidence"]["execution"].get("jobs", {}).items():
    for job in versions.values():
        known.setdefault(job["kernel"], []).append(
            {"kind": kind, "version": job["version"], "recorded_outcome": job.get("outcome")}
        )


def inspect(kernel):
    client = KaggleApi()
    client.authenticate()
    row = {"kernel": kernel, "recorded_versions": known.get(kernel, [])}
    try:
        row["remote_status"] = str(client.kernels_status(kernel).status).upper().rsplit(".", 1)[-1]
    except Exception as error:
        row["remote_status"] = "UNKNOWN"
        row["query_error"] = type(error).__name__
    return row


with ThreadPoolExecutor(max_workers=4) as pool:
    jobs = list(pool.map(inspect, sorted(refs)))
result = {
    "checked_at_utc": datetime.now(UTC).isoformat(),
    "listing_matches": listed,
    "listing_error": list_error,
    "jobs": jobs,
}
path = artifacts / "notebook_status_audit.json"
path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
print(json.dumps(result, ensure_ascii=False, indent=2))
