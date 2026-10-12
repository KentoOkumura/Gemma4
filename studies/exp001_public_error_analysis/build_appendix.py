"""Refresh only the task evidence table in the authored report."""

import csv
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
report = ROOT / "docs/surveys/gemma4-public-eda-exp001-errors_20261010.md"
with (HERE / "failure_causes.csv").open() as stream:
    rows = list(csv.DictReader(stream))
assert len(rows) == 75
lines = ["| 課題 | 確認した原因 | 証拠 |", "| --- | --- | --- |"]
for row in rows:
    cause = row["cause"].replace("|", "\\|")
    evidence = (
        f"[評価](../../{row['test_output_path']}) / "
        f"[修正](../../{row['patch_path']}) / [操作](../../{row['trace_path']})"
    )
    for key in ("test_output_path", "patch_path", "trace_path"):
        assert (ROOT / row[key]).is_file(), row[key]
    lines.append(f"| `{row['instance_id']}` | {cause} | {evidence} |")
before, rest = report.read_text().split("<!-- BEGIN FAILURE CAUSES -->", 1)
_, after = rest.split("<!-- END FAILURE CAUSES -->", 1)
report.write_text(
    before
    + "<!-- BEGIN FAILURE CAUSES -->\n\n"
    + "\n".join(lines)
    + "\n\n<!-- END FAILURE CAUSES -->"
    + after
)
print(f"Recorded {len(rows)} reviewed causes and verified {len(rows) * 3} evidence links")
