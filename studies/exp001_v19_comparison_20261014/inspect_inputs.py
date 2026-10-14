import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
V19 = ROOT / "experiments/exp003_v19_reference_reproduction/artifacts/kaggle_v4/output/artifacts"
BASE = ROOT / "experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts"
PAIR = (
    ROOT / "experiments/exp003_v19_reference_reproduction/artifacts/rescore_v1/paired_results.csv"
)
paired = list(csv.DictReader(PAIR.open()))
tasks = {
    r["instance_id"]: r
    for r in map(json.loads, (ROOT / "data/raw/tasks.jsonl").read_text().splitlines())
}
for row in paired:
    if int(row["delta"]):
        print(
            json.dumps(
                {
                    "id": row["instance_id"],
                    "delta": row["delta"],
                    "problem": tasks[row["instance_id"]]["problem_statement"],
                },
                ensure_ascii=False,
            )
        )
for name, directory in [("base", BASE), ("v19", V19)]:
    rows = json.loads((directory / "task_results.json").read_text())
    task_id = "fastapi_14964"
    key = hashlib.sha256(task_id.encode()).hexdigest()[:24]
    trace = json.loads(
        (directory / f"tasks/{key}/agent/attempt_001/traces/trace_{task_id}.json").read_text()
    )
    print(name, "TRACE KEYS", list(trace))
    print(
        name,
        "TRACE METADATA",
        json.dumps({k: v for k, v in trace.items() if k != "steps"}, ensure_ascii=False)[:2500],
    )
    for step in trace["steps"][:5]:
        print(name, "STEP", json.dumps(step, ensure_ascii=False)[:2500])
    record = next(r for r in rows if r["instance_id"] == task_id)
    print(
        name,
        "RESULT",
        json.dumps(
            {
                k: v
                for k, v in record.items()
                if k not in ("agent_patch", "test_output", "evidence_sha256")
            },
            ensure_ascii=False,
        )[:2000],
    )
