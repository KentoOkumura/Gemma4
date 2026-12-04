"""Record terminal scoring evidence after record-exp has set the same ref to error."""

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp004_budget_control_local_edit"
PATH = EXP / "artifacts/submission_v1/scoring_failure_57503648.json"
evidence = json.loads(PATH.read_text())
metrics_path = EXP / "metrics.json"
metrics = json.loads(metrics_path.read_text())
ref = evidence["submission_ref"]
record = metrics["submissions"][ref]
assert record["submission_status"] == "error"
assert record["public_lb"] is None and record["private_lb"] is None
assert evidence["download_submission"]["sha256"] == record["submission_sha256"]
assert evidence["download_submission"]["matches_evaluated_zip"]
observations = (EXP / "artifacts/submission-monitor-57503648.log").read_text().splitlines()
first_error = next(
    row.split(" ", 1)[0]
    for row in observations
    if "submission-status: error" in row and f"ref: {ref}" in row
)
terminal = datetime.fromisoformat(first_error)
started = datetime.fromisoformat(record["monitor_started_at"])
elapsed = round((terminal - started).total_seconds() / 60, 2)
record.update(
    raw_api_status=evidence["get_submission"]["api_status"],
    error_description=evidence["get_submission"]["error_description"],
    failure_reason="notebook_unhandled_error",
    root_cause="unidentified",
    first_terminal_observed_at=first_error,
    error_detail_observed_at=evidence["observed_at"],
    scoring_elapsed_minutes=elapsed,
    scoring_elapsed_basis="first_status_check_to_terminal_observation_upper_bound",
    scoring_elapsed_note=(
        "Includes queue time and the interval without polling; "
        "not the hidden execution duration or the exact failure time."
    ),
    failure_evidence=str(PATH.relative_to(EXP)),
)
official = metrics["evidence"]["official_submission_v1"]
official["terminal_observation"] = evidence | {
    "artifact": str(PATH.relative_to(EXP)),
    "artifact_sha256": hashlib.sha256(PATH.read_bytes()).hexdigest(),
    "first_terminal_observed_at": first_error,
    "submission_tests_passed_after_failure": 4,
    "resubmitted": False,
    "agent_code_changed": False,
}
official["unverified"] = [
    "hidden scoring traceback and failure stage",
    "official parser behavior",
    "public/private leaderboard score (scoring failed)",
]
metrics["notes"] = (
    "既存exp001との全129課題参考比較は54対46件、生成環境とparser条件に差あり。"
    "公式ref 57503648はNotebook Threw Exceptionで採点失敗、LB未取得・原因未特定。"
    "提出ZIP一致・静的検証・提出Notebookの4テストを再確認。採否・実験完了は未判断。"
)
metrics["updated_at"] = datetime.now(UTC).isoformat()
metrics_path.write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n")
print(
    json.dumps(
        {
            "submission_ref": ref,
            "first_terminal_observed_at": first_error,
            "scoring_elapsed_minutes_upper_bound": elapsed,
            "experiment_status_preserved": metrics["status"],
            "representative_cv_preserved": metrics["cv"],
        },
        ensure_ascii=False,
        indent=2,
    )
)
