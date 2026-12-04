"""Summarize saved v7 timings to contextualize the official timeout."""

import hashlib
import json
import statistics
from pathlib import Path

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
source = EXP / "artifacts/kaggle_inference_v13/artifacts/full_generation_v7/budget_control_local_edit/task_results.json"
rows = json.loads(source.read_text())
finished = [row for row in rows if row.get("state") == "finished"]
assert len(finished) == 128
timings = [row["timing"] for row in finished]
keys = ["task_total_seconds", "sandbox_setup_seconds", "agent_seconds",
        "generation_pipeline_seconds", "verification_seconds"]
totals = {key: sum(row[key] for row in timings) for key in keys}
agent_seconds = [row["agent_seconds"] for row in timings]
report = {
    "source": str(source.relative_to(EXP)),
    "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
    "finished_tasks": len(finished), "denominator": 129,
    "interrupted_tasks_excluded_from_timing": 1,
    "sum_seconds": totals,
    "sum_hours": {key: value / 3600 for key, value in totals.items()},
    "agent_seconds_mean": statistics.mean(agent_seconds),
    "agent_seconds_median": statistics.median(agent_seconds),
    "agent_seconds_max": max(agent_seconds),
    "task_session_timeout_count": sum("session timeout" in (row.get("error_message") or "").lower() for row in finished),
    "hidden_runtime_inferred": False,
    "limitation": "Public finished tasks only; missing interrupted task and session setup; hidden task count and timing unknown.",
}
path = EXP / "artifacts/submission_v2/public_timing_for_timeout.json"
path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
print(json.dumps(report, ensure_ascii=False, indent=2))
