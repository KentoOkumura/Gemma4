"""Record a bounded progress readout from version 9 live logs, without restarting it."""

import argparse
import hashlib
import json
import re
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp004_budget_control_local_edit"
RUN = "inference_v9_full_generation_v6_resume"
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("log", type=Path)
args = parser.parse_args()
raw = args.log.read_bytes()
log = raw.decode()
rows = {}
gpus = []
for line in log.splitlines():
    if line.startswith('{"instance_id":'):
        row = json.loads(line)
        assert row["instance_id"] not in rows or rows[row["instance_id"]] == row
        rows[row["instance_id"]] = row
    elif line.startswith('{"gpus":'):
        gpus = json.loads(line)["gpus"]
started = list(dict.fromkeys(re.findall(r"\[\d+/129\] budget_control_local_edit: (\S+)", log)))
retained = re.findall(r"^(\S+): retain first attempt finished$", log, re.M)
retained = list(dict.fromkeys(retained))
assert retained == ["fastapi_15661", "fastapi_15588"]
assert not set(retained) & set(started)
assert set(rows) <= set(started)
old_root = EXP / "artifacts/kaggle_inference_v8/artifacts/full_generation_v6/budget_control_local_edit"
old = {r["instance_id"]: r for r in json.loads((old_root / "task_results.json").read_text())}
outcomes = {key: old[key]["resolved"] for key in retained}
outcomes.update({key: row["resolved"] for key, row in rows.items()})
errors = Counter()
for row in rows.values():
    errors.update(row["control_evidence"]["pre_execution_script_errors"])
baseline_root = EXP / "artifacts/kaggle_control_v2/artifacts/budget_fit"
baseline = {r["instance_id"]: r for r in json.loads((baseline_root / "task_results.json").read_text())}
old_contract = json.loads((old_root / "manifest.json").read_text())["contract"]
baseline_contract = json.loads((baseline_root / "manifest.json").read_text())["contract"]
fields = ["common_contract", "tasks_sha256", "task_ids", "gpus", "python", "official_versions",
          "installed_versions", "inputs", "wheelhouse", "model"]
conditions = {field: old_contract[field] == baseline_contract[field] for field in fields}
common = [key for key in outcomes if baseline[key]["state"] == "finished"]
now = datetime.now(UTC).isoformat()
summary = {
    "observed_at": now, "kernel_version": 9, "basis": "live stdout, not downloaded task artifacts",
    "new_finished_tasks": len(rows), "retained_finished_tasks": len(retained),
    "finished_tasks": len(outcomes), "resolved_finished_tasks": sum(outcomes.values()),
    "resolved_task_ids": [key for key, resolved in outcomes.items() if resolved],
    "denominator": 129, "in_progress_task_ids": [key for key in started if key not in rows],
    "unstarted_tasks": 129 - len(retained) - len(started),
    "capture_installed_observed": "Raw capture plugin installed" in log,
    "retained_first_tasks_observed": True, "model_generation_started": bool(started),
    "started_task_ids": started,
    "new_tasks_with_body_change": sum(r["control_evidence"]["body_changed_at_last_operation"] for r in rows.values()),
    "new_tasks_without_body_change": sum(not r["control_evidence"]["body_changed_at_last_operation"] for r in rows.values()),
    "new_tasks_with_pre_execution_errors": sum(bool(r["control_evidence"]["pre_execution_script_errors"]) for r in rows.values()),
    "new_pre_execution_script_errors": dict(errors),
    "new_official_budgeted_calls": sum(r["control_evidence"]["official_budgeted_calls"] for r in rows.values()),
    "new_internal_operations": sum(r["control_evidence"]["internal_operations"] for r in rows.values()),
    "new_tasks_with_counting_differences": [key for key, r in rows.items() if r["control_evidence"]["counting_differences"]],
    "new_tasks_without_established_control": [key for key, r in rows.items() if not r["control_evidence"]["control_established"]],
    "new_tasks_with_possible_bypass": [key for key, r in rows.items() if r["control_evidence"]["potential_control_bypass_lines"]],
    "shared_server_failure_in_log": "Shared model server is unavailable" in log,
    "source_log_sha256": hashlib.sha256(raw).hexdigest(),
    "saved_control_comparison": {
        "generation_and_evaluation_manifest_fields_equal": conditions,
        "common_finished_tasks": len(common),
        "control_resolved": sum(baseline[key]["resolved"] for key in common),
        "candidate_resolved": sum(outcomes[key] for key in common),
        "control_only": [key for key in common if baseline[key]["resolved"] and not outcomes[key]],
        "candidate_only": [key for key in common if outcomes[key] and not baseline[key]["resolved"]],
        "limitation": "Candidate task outputs and JUnit not downloaded; live-log comparison is provisional",
    },
}
destination = EXP / "artifacts/deployment/inference_v9/live_review_20261021.json"
destination.write_text(json.dumps({"summary": summary, "new_task_log_rows": list(rows.values())}, ensure_ascii=False, indent=2) + "\n")
metrics_path = EXP / "metrics.json"
metrics = json.loads(metrics_path.read_text())
run = metrics["evidence"]["execution_runs"][RUN]
run.update({key: summary[key] for key in ("observed_at", "capture_installed_observed", "retained_first_tasks_observed", "model_generation_started", "started_task_ids")})
run["live_progress"] = summary
run["live_progress_file"] = str(destination.relative_to(EXP))
if gpus:
    run["gpus"] = gpus
full = metrics["evidence"]["full_generation_v6"]
full["summary_source_run"] = "inference_v8_full_generation_v6"
full["current_run"] = RUN
full["live_progress_reference"] = f"evidence.execution_runs.{RUN}.live_progress"
full["reason"] = "Full evaluation incomplete; current progress is from live logs and not yet audited against saved task artifacts"
metrics_path.write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n")
print(json.dumps(summary, ensure_ascii=False, indent=2))
