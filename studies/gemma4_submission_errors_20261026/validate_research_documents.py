"""Run existing document validators on the files maintained by this investigation."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from scripts import check_markdown_links  # noqa: E402
from scripts.update_survey_index import load_report  # noqa: E402

REPORT = ROOT / "docs/surveys/gemma4-submission-system-errors_20261026.md"
EXP = ROOT / "experiments/exp006_budget_aware_official_tools"
FILES = [
    REPORT,
    ROOT / "docs/surveys/README.md",
    ROOT / "docs/discussions/README.md",
    EXP / "README.md",
    EXP / "result.md",
    EXP / "SESSION_NOTES.md",
    EXP / "requirements.md",
]

report = load_report(REPORT)
assert report.status == "final"
check_markdown_links.markdown_files = lambda: FILES
errors, unverified = check_markdown_links.check_links()
result = {
    "files": [str(path.relative_to(ROOT)) for path in FILES],
    "report_metadata_valid": True,
    "local_link_errors": errors,
    "unverified_local_links": unverified,
}
Path(__file__).with_name("document_validation.json").write_text(
    json.dumps(result, ensure_ascii=False, indent=2) + "\n"
)
print(json.dumps(result, ensure_ascii=False, indent=2))
raise SystemExit(bool(errors or unverified))
