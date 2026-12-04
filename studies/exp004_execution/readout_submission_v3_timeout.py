"""Summarize saved public timings for the seven-minute submission failure."""

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
BASE = EXP / "artifacts/kaggle_inference_v15/artifacts/full_generation_v8/budget_control_local_edit"
source = BASE / "task_results.json"
rows = json.loads(source.read_text())
finished = [row for row in rows if row["state"] == "finished"]
previous = json.loads((EXP / "artifacts/v15_final_readout.json").read_text())
sums = {
    key: sum(row["timing"][key] for row in finished)
    for key in previous["finished_task_timing_sum_seconds"]
}
assert sums == previous["finished_task_timing_sum_seconds"]
agents = [row["timing"]["agent_seconds"] for row in finished]
report = {
    "observed_at": datetime.now(UTC).isoformat(),
    "source": str(source.relative_to(EXP)),
    "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
    "tasks_in_result": len(rows),
    "finished_tasks": len(finished),
    "resolved": sum(bool(row["resolved"]) for row in rows),
    "interrupted_tasks": [row["instance_id"] for row in rows if row["state"] == "interrupted"],
    "sum_seconds": sums,
    "agent_seconds_max": max(agents),
    "agent_seconds_above_421_count": sum(value > 421 for value in agents),
    "agent_seconds_above_430_count": sum(value > 430 for value in agents),
    "agent_timeout_messages": sum(
        "session timeout (7 min)" in (row.get("error_message") or "") for row in finished
    ),
    "longest_agents": [
        {
            "instance_id": row["instance_id"],
            "agent_seconds": row["timing"]["agent_seconds"],
            "error_message": row.get("error_message"),
        }
        for row in sorted(finished, key=lambda row: row["timing"]["agent_seconds"], reverse=True)[
            :5
        ]
    ],
    "remaining_seconds_relative_to_12_hours_for_finished_generation_only": (
        12 * 3600 - sums["generation_pipeline_seconds"]
    ),
    "included": ["finished task sandbox setup", "finished task agent generation"],
    "excluded": ["interrupted initial attempt", "shared session initialization", "patch grading"],
    "hidden_runtime_observed": False,
    "interpretation": (
        "The finished public generation subtotal does not establish hidden completion within "
        "12 hours. Public patch grading time is separate and is not added to the agent budget."
    ),
}
output = EXP / "artifacts/submission_v3/public_timing_for_timeout.json"
assert not output.exists(), "Preserve the original timing readout"
output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
print(json.dumps(report, indent=2, ensure_ascii=False))
