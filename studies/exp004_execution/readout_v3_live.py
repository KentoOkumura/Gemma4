"""Summarize completed task events from the candidate's live log, deduplicating SSE replay."""

import json
import re
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
log_path = Path("/tmp/exp004-inference-v3-live.log")
log = log_path.read_text()
rows = {}
for line in log.splitlines():
    if not line.startswith('{"instance_id":'):
        continue
    row = json.loads(line)
    if "control_evidence" in row:
        previous = rows.get(row["instance_id"])
        assert previous is None or previous == row, "Conflicting task completion events"
        rows[row["instance_id"]] = row
assert rows, "No completed task events"
started = list(dict.fromkeys(re.findall(r"\[(\d+)/129\] budget_control_local_edit: (\S+)", log)))
errors = Counter()
for row in rows.values():
    errors.update(row["control_evidence"]["pre_execution_script_errors"])
timeout_ids = set(re.findall(r"Task (\S+) agent timed out\.", log)) & rows.keys()
observed = datetime.now(UTC)
report = {
    "observed_at": observed.isoformat(),
    "kernel_id": "kentookumura/exp004-budget-control-local-edit-inference",
    "kernel_version": 3,
    "generation_revision": "v3",
    "source": "live SSE task completion events; raw trace and output audit pending",
    "denominator": 129,
    "completed_task_count": len(rows),
    "resolved_count": sum(row["resolved"] for row in rows.values()),
    "last_started_task": {"index": int(started[-1][0]), "instance_id": started[-1][1]},
    "pre_execution_script_errors": dict(errors),
    "tasks_with_pre_execution_errors": sum(bool(row["control_evidence"]["pre_execution_script_errors"]) for row in rows.values()),
    "script_requests": sum(row["control_evidence"]["script_requests"] for row in rows.values()),
    "internal_operations": sum(row["control_evidence"]["internal_operations"] for row in rows.values()),
    "agent_timeout_count": len(timeout_ids),
    "agent_timeout_task_ids": sorted(timeout_ids),
    "tasks_with_body_edit": sum(row["control_evidence"]["first_body_edit_operation"] is not None for row in rows.values()),
    "tasks_with_counting_differences": sum(bool(row["control_evidence"]["counting_differences"]) for row in rows.values()),
    "root_cause_from_raw_trace_confirmed": False,
    "rows": list(rows.values()),
}
relative = f"artifacts/live_readout_v3_{observed:%Y%m%dT%H%M%SZ}.json"
(EXP / relative).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
metrics_path = EXP / "metrics.json"
metrics = json.loads(metrics_path.read_text())
run = metrics["evidence"]["execution_runs"]["inference_v3"]
run.update(
    official_compile_observed=True,
    task_generation_observed=True,
    live_readout=relative,
    live_readout_observed_at=report["observed_at"],
)
metrics["evidence"]["call_interface_repair"].update(
    model_generation_started=True, official_compile_checked=True,
    pre_execution_errors_persist_observed=True,
)
metrics["evidence"]["implementation"]["official_compile_checked"] = True
metrics_path.write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n")
print(json.dumps({key: value for key, value in report.items() if key != "rows"}, indent=2))
print(f"Saved {relative}")
