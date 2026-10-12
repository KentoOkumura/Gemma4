"""Read one submission by exact ref or uniquely match this initial submission."""

import argparse
import csv
import json
from datetime import UTC, datetime
from pathlib import Path

from kaggle.api.kaggle_api_extended import KaggleApi

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp001_budget_fit_baseline"
parser = argparse.ArgumentParser()
parser.add_argument("--submission-ref")
parser.add_argument("--match-message")
args = parser.parse_args()
if bool(args.submission_ref) == bool(args.match_message):
    raise ValueError("Specify an exact ref or one unique submission message")
api = KaggleApi()
api.authenticate()
rows = api.competition_submissions("gemma-4-developer-agent", page_size=100) or []
matches = [
    row
    for row in rows
    if (args.submission_ref and str(row.ref) == args.submission_ref)
    or (args.match_message and row.description == args.match_message)
]
if len(matches) != 1:
    raise ValueError(f"Expected exactly one submission; found {len(matches)}")
row = matches[0]
if args.match_message:
    before_path = EXP / "artifacts/submissions_before_budget_fit.csv"
    lines = before_path.read_text().splitlines()
    if lines and lines[0].startswith("ref,"):
        before = {r["ref"] for r in csv.DictReader(lines)}
    elif lines == ["No submissions found"]:
        before = set()
    else:
        raise ValueError("Missing or unrecognized pre-submission list")
    if str(row.ref) in before:
        raise ValueError("Matched submission already existed before this submit")
observed = {
    "submission_ref": str(row.ref),
    "submitted_at": row.date.isoformat(),
    "description": row.description,
    "file_name": row.file_name,
    "submission_status": row.status.name.lower(),
    "public_lb": row.public_score or None,
    "private_lb": row.private_score or None,
    "error_description": row.error_description or None,
    "observed_at": datetime.now(UTC).isoformat(),
    "url": row.url,
}
path = EXP / "artifacts/submission_ref_current.json"
path.write_text(json.dumps(observed, ensure_ascii=False, indent=2) + "\n")
with (EXP / "artifacts/submission_observations.jsonl").open("a") as stream:
    stream.write(json.dumps(observed, ensure_ascii=False) + "\n")
print(json.dumps(observed, ensure_ascii=False))
