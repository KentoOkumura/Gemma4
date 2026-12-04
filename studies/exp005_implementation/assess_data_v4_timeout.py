"""Summarize completed v4 tasks and fetch only small checkpoint evidence."""

import hashlib
import json
from collections import Counter
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from kaggle.api.kaggle_api_extended import KaggleApi

from inspect_output_inventory import inspect
from run_environment_repair import fetch_json

ART = Path("experiments/exp005_external_rebench_edit_sft/artifacts")
LOG = ART / "kaggle_data_v4_end_20261022.log"
DEST = ART / "data_v4_timeout_metadata_20261022"
KERNEL = "kentookumura/exp005-external-rebench-edit-sft-data"
rows = []
markers = []
for line in LOG.read_text(errors="replace").splitlines():
    try:
        row = json.loads(line)
    except (ValueError, TypeError):
        continue
    if not isinstance(row, dict):
        continue
    if row.get("stage") == "task_result":
        rows.append(row)
    if row.get("stage") == "teacher_repair_input_verified" or "split_counts" in row:
        markers.append(row)
assert len({r["instance_id"] for r in rows}) == len(rows)
assert [r["completed"] for r in rows] == list(range(1, len(rows) + 1))
assert {r["total"] for r in rows} == {5219}
verified = [r for r in rows if r["environment_verified"]]
teacher = [r for r in rows if r["teacher_examples"]]
outcomes = Counter(
    "environment_verified" if r["environment_verified"] else (r["reason"] or "unknown").split(":", 1)[0]
    for r in rows
)
repairs = [r for r in rows if r["instance_id"] in {
    "meltano__sdk-1881", "tox-dev__sphinx-autodoc-typehints-474", "qiskit__qiskit-terra-5662"
}]
selected = list(dict.fromkeys(
    [r["instance_id"] for r in repairs] + [teacher[0]["instance_id"], rows[-1]["instance_id"]]
))
api = KaggleApi()
api.authenticate()
fetched = []
for name in ["artifacts/corpus/input_manifest.json", "artifacts/corpus/diagnostics.json"] + [
    f"artifacts/corpus/task_audits/{issue}/issue_checkpoint.json" for issue in selected
]:
    try:
        value, digest = fetch_json(api, KERNEL, 4, name, DEST)
        record = {"name": name, "sha256": digest, "value": value}
        if name.endswith("issue_checkpoint.json"):
            audit_name = name.rsplit("/", 1)[0] + "/audit.json"
            audit, audit_sha = fetch_json(api, KERNEL, 4, audit_name, DEST)
            assert audit_sha == value["files"]["audit.json"]
            record.update(audit=audit, audit_sha256=audit_sha, audit_matches_checkpoint=True)
        fetched.append(record)
    except Exception as error:
        response = getattr(error, "response", None)
        fetched.append({"name": name, "error": type(error).__name__,
                        "http_status": response.status_code if response is not None else None})
remote = inspect({"kind": "data", "kernel": KERNEL, "version": 4})
assert remote["latest_version"] == 4
assert remote["version_status"].get("failureMessage") == (
    "Your notebook was stopped because it exceeded the max allowed execution duration."
)
report = {
    "at_jst": datetime.now(ZoneInfo("Asia/Tokyo")).isoformat(), "remote": remote,
    "log": {"path": str(LOG), "sha256": hashlib.sha256(LOG.read_bytes()).hexdigest(),
            "bytes": LOG.stat().st_size},
    "input_markers": markers, "processed_issues_observed": len(rows), "expected_issues": 5219,
    "environment_verified_observed": len(verified),
    "teacher_issues_observed": len(teacher),
    "teacher_examples_observed": sum(r["teacher_examples"] for r in rows),
    "teacher_error_counts": dict(Counter(r["teacher_error"] for r in verified if r["teacher_error"])),
    "outcome_counts": dict(outcomes), "repaired_tasks": repairs, "last_completed": rows[-1],
    "last_log_lines": LOG.read_text(errors="replace").splitlines()[-8:],
    "metadata": fetched,
    "partial_outputs_fully_verified": False,
    "additional_push_performed": False, "recurring_monitor": "PAUSED",
}
target = ART / "data_v4_timeout_assessment_20261022.json"
target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
print(json.dumps({k: v for k, v in report.items() if k not in {"metadata", "remote", "last_log_lines"}}, ensure_ascii=False, indent=2))
print(json.dumps({"metadata": [{k: v for k, v in r.items() if k not in {"value", "audit"}} for r in fetched]}, indent=2))
