"""Summarize task outcomes from the current data v3 log without rerunning tasks."""

import hashlib
import json
import re
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

exp = Path("experiments/exp005_external_rebench_edit_sft")
artifacts = exp / "artifacts"
path = artifacts / "kaggle_data_v3_result_review_20261020.log"
text = path.read_text(errors="replace")
rows = {}
for match in re.finditer(r"^\[(\d+)/(\d+)\] ([^:\n]+): (.+)$", text, re.M):
    index, total, issue, outcome = match.groups()
    row = {"index": int(index), "total": int(total), "instance_id": issue, "outcome": outcome}
    if issue in rows and rows[issue] != row:
        raise ValueError("Conflicting result for " + issue)
    rows[issue] = row
split = next(
    (json.loads(line) for line in text.splitlines() if line.startswith('{"split_counts":')),
    None,
)
counts = dict(Counter(row["outcome"] for row in rows.values()))
report = {
    "checked_at": datetime.now(UTC).isoformat(),
    "version": 3,
    "log": str(path.resolve()),
    "log_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
    "split": split,
    "completed_task_checks": len(rows),
    "last_completed_index": max((row["index"] for row in rows.values()), default=0),
    "outcome_counts": counts,
    "verified_label_means": "environment passed empty/gold checks; teacher examples not proven by this label",
    "teacher_example_count": None,
    "warning_sandboxes": len(set(re.findall(r"ensurepip unavailable in sandbox ([\w-]+)", text))),
    "rows": list(rows.values()),
}
output = artifacts / "data_v3_task_result_review_20261020.json"
output.write_text(json.dumps(report, indent=2) + "\n")
print(json.dumps({key: value for key, value in report.items() if key != "rows"}, indent=2))
