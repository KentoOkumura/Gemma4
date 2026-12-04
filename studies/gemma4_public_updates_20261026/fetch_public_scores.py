"""Read public notebook viewer metadata without executing notebook sources."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime
import json
from pathlib import Path
import re
import requests

HERE = Path(__file__).resolve().parent
OUT = HERE / "public_scores"
OUT.mkdir(exist_ok=True)
listing = json.loads((HERE / "listings.json").read_text())
selection = json.loads((HERE / "selection.json").read_text())
refs = list(dict.fromkeys(
    [r["ref"] for r in listing["notebooks"]["scoreDescending"][:40]]
    + selection["notebooks"]
))


def fetch(ref):
    owner, slug = ref.split("/")
    request = {"authorUserName": owner, "kernelSlug": slug, "kernelVersionId": 0, "tab": "code"}
    response = requests.post(
        "https://www.kaggle.com/api/i/kernels.LegacyKernelsService/GetKernelViewModel",
        json=request, timeout=45,
    )
    response.raise_for_status()
    data = response.json()
    (OUT / (ref.replace("/", "__") + ".json")).write_text(json.dumps({
        "retrieved_at": datetime.now(UTC).isoformat(), "request": request, "data": data,
    }, ensure_ascii=False, indent=2))
    run = data.get("kernelRun") or {}
    best = data.get("bestSubmissionScore") or {}
    best_id_match = re.search(r"scriptVersionId=(\d+)", best.get("kernelSessionUrl", ""))
    row = {"ref": ref, "best": best, "submission": data.get("submission"),
           "latest": {k: run.get(k) for k in ["id", "kernelVersionNumber", "status", "dateCreated"]},
           "best_version_id": int(best_id_match.group(1)) if best_id_match else None}
    if row["best_version_id"] and row["best_version_id"] != run.get("id"):
        request["kernelVersionId"] = row["best_version_id"]
        response = requests.post(
            "https://www.kaggle.com/api/i/kernels.LegacyKernelsService/GetKernelViewModel",
            json=request, timeout=45,
        )
        response.raise_for_status()
        fixed = response.json()
        (OUT / (ref.replace("/", "__") + "_best.json")).write_text(json.dumps({
            "retrieved_at": datetime.now(UTC).isoformat(), "request": request, "data": fixed,
        }, ensure_ascii=False, indent=2))
        row["best_submission"] = fixed.get("submission")
        row["best_returned_run_id"] = (fixed.get("kernelRun") or {}).get("id")
    return row


rows = []
with ThreadPoolExecutor(max_workers=3) as pool:
    jobs = {pool.submit(fetch, ref): ref for ref in refs}
    for job in as_completed(jobs):
        try:
            row = job.result()
        except Exception as exc:
            row = {"ref": jobs[job], "error": str(exc)}
        rows.append(row)
        (OUT / "summary.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2))
        print(json.dumps(row, ensure_ascii=False), flush=True)
