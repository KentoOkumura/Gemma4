"""Compare the two cancelled runs and extract the implicated task for inspection."""

# ruff: noqa: I001
import json
from collections import Counter

import run_corpus_continuation_20261025 as run
from data_pipeline import file_sha

report = json.loads((run.ART / "worker001_v5_cancellation_20261025.json").read_text())
print("OBSERVATION", report["finished_at_jst"])
for kind, row in report["jobs"].items():
    print(
        json.dumps(
            {
                "kind": kind,
                "version": row["after"]["version"],
                "status": row["after"]["version_status"],
                "processed_in_log": row["log"]["processed_in_log"],
                "teacher_examples_in_log": row["log"]["teacher_examples_in_log"],
                "last_events": row["log"]["last_events"][-2:],
            },
            ensure_ascii=False,
        )
    )
task_id = "http-apis__hydrus-591"
for line in (run.ART / "external_inputs/tasks.jsonl").open():
    task = json.loads(line)
    if task["instance_id"] == task_id:
        break
else:
    raise ValueError("Task not present in frozen input")
destination = run.ART / "worker001_v5_hydrus_task_20261025.json"
run.chain.repair.execution.save(destination, task)
print(
    "TASK",
    json.dumps(
        {
            key: task[key]
            for key in (
                "instance_id",
                "repo",
                "base_commit",
                "install_config",
                "patch",
                "test_patch",
            )
        },
        ensure_ascii=False,
        indent=2,
    ),
)
comparisons = {}
for version, path in (
    (4, run.ART / "teacher_workers_end_20261025/data_worker_001-v4.log"),
    (5, run.ART / "worker001_v5_review_data_worker_001_v5_20261025.log"),
):
    events = []
    for line in path.read_text().splitlines():
        try:
            value = json.loads(line[line.find("{") :])
        except ValueError:
            continue
        if isinstance(value, dict) and value.get("stage"):
            events.append(value)
    tasks = [event for event in events if event["stage"] == "task_result"]
    comparisons[str(version)] = {
        "log_path": str(path),
        "log_sha256": file_sha(path),
        "processed_in_log": len(tasks),
        "teacher_examples_in_log": sum(event.get("teacher_examples", 0) for event in tasks),
        "last_events": events[-4:],
        "target_stages": dict(
            Counter(event["stage"] for event in events if event.get("instance_id") == task_id)
        ),
    }
run.chain.repair.execution.save(
    run.ART / "worker001_v4_v5_log_comparison_20261025.json", comparisons
)
print("COMPARISON", json.dumps(comparisons, ensure_ascii=False))
