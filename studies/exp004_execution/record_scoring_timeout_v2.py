"""Record confirmed timeout and public timing evidence for the exact submission."""

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
OUT = EXP / "artifacts/submission_v2"
ref = "57599247"
failure_path = OUT / f"scoring_timeout_{ref}.json"
failure = json.loads(failure_path.read_text())
timing_path = OUT / "public_timing_for_timeout.json"
timing = json.loads(timing_path.read_text())
path = EXP / "metrics.json"
metrics = json.loads(path.read_text())
record = metrics["submissions"][ref]
assert record["submission_status"] == "runtime_limit_exceeded"
assert record["public_lb"] is None and record["private_lb"] is None
assert failure["download_submission"]["sha256"] == record["submission_sha256"]
assert failure["download_submission"]["matches_evaluated_zip"]
log = (OUT / "scoring-check-20261025.log").read_text().splitlines()
first_error = next(line.split(" ", 1)[0] for line in log
                   if "submission-status: error" in line and f"ref: {ref}" in line)
elapsed = round((datetime.fromisoformat(first_error) - datetime.fromisoformat(record["monitor_started_at"])).total_seconds() / 60, 2)
record.update({
    "raw_api_status": failure["get_submission"]["api_status"],
    "error_description": failure["get_submission"]["error_description"],
    "failure_reason": "runtime_limit_exceeded",
    "root_cause": "unidentified; public aggregate generation already exceeds 12 hours; hidden task logs unavailable",
    "first_terminal_observed_at": first_error,
    "error_detail_observed_at": failure["observed_at"],
    "scoring_elapsed_minutes": elapsed,
    "scoring_elapsed_basis": "first_ref_specific_status_observation_to_terminal_observation_upper_bound",
    "scoring_elapsed_note": "Includes queue time and unmonitored interval; neither hidden execution duration nor exact failure time.",
    "failure_evidence": str(failure_path.relative_to(EXP)),
    "hidden_elapsed_seconds": None,
})
official = metrics["evidence"]["official_submission_v2"]
official["terminal_observation"] = failure | {
    "artifact": str(failure_path.relative_to(EXP)),
    "artifact_sha256": hashlib.sha256(failure_path.read_bytes()).hexdigest(),
    "first_terminal_observed_at": first_error,
    "agent_code_changed": False,
}
official["public_timing_readout"] = timing | {
    "artifact": str(timing_path.relative_to(EXP)),
    "official_agent_budget_hours": 12,
    "official_budget_scope": "all task patch generation including sandbox setup; excluding patch validation",
    "official_budget_source": "https://www.kaggle.com/competitions/gemma-4-developer-agent/overview",
    "public_finished_generation_exceeds_budget_seconds": timing["sum_seconds"]["generation_pipeline_seconds"] - 12 * 3600,
    "pre_submission_budget_verification_gap": "split public completion did not establish completion within official aggregate budget",
    "not_evidence_of_hidden_parser_failure": True,
}
official["unverified"] = ["hidden failing stage and task count", "hidden operation and parser progress", "actual hidden execution duration", "Public/Private LB (timed out)"]
metrics["notes"] = (
    "文字列形式v7の公開評価は42/129（128終了・初回中断1）、既存exp001は54/129。"
    "公式ref 57599247は時間制限超過でLB未取得。公開終了128課題の生成処理合計は約12.36時間で公式12時間予算を超える。"
    "hidden側の詳細工程・parser停止の有無は不明。代表CVは旧v6の46/129を保持。採否・実験完了は未判断。"
)
metrics["updated_at"] = datetime.now(UTC).isoformat()
path.write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n")
print(json.dumps({"submission_ref": ref, "submission_status": record["submission_status"],
                  "scoring_elapsed_minutes_upper_bound": elapsed,
                  "public_generation_seconds": timing["sum_seconds"]["generation_pipeline_seconds"],
                  "experiment_status_preserved": metrics["status"],
                  "representative_cv_preserved": metrics["cv"]}, indent=2))
