"""Monitor one approved ref, then record its final scoring result locally."""

import argparse
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXP_NAME = "exp001_budget_fit_baseline"
parser = argparse.ArgumentParser()
parser.add_argument("--submission-ref", required=True)
parser.add_argument("--timeout-minutes", type=int, default=2880)
args = parser.parse_args()
if not args.submission_ref.isdigit():
    raise ValueError("Submission ref must be numeric")
if args.timeout_minutes <= 0:
    raise ValueError("Monitor timeout must be positive")
monitor = ROOT / ".agents/skills/kaggle-submit-monitor/scripts/monitor_submission.py"
log = ROOT / "experiments" / EXP_NAME / f"artifacts/submission_{args.submission_ref}_monitor.log"
completed = subprocess.run(
    [
        "uv",
        "run",
        "python",
        str(monitor),
        EXP_NAME,
        "--submission-ref",
        args.submission_ref,
        "--log-file",
        str(log),
        "--poll-seconds",
        "300",
        "--timeout-minutes",
        str(args.timeout_minutes),
    ],
    cwd=ROOT,
)
if completed.returncode not in (0, 3):
    raise SystemExit(completed.returncode)
for script in ("read_budget_fit_submission.py", "record_budget_fit_submission.py"):
    subprocess.run(
        [
            "uv",
            "run",
            "python",
            str(Path(__file__).with_name(script)),
            "--submission-ref",
            args.submission_ref,
        ],
        cwd=ROOT,
        check=True,
    )
