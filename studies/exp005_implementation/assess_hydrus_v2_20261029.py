"""Keep successful test logs distinct from a backend-cancelled session's publication."""

# ruff: noqa: I001
import json

from kaggle.api.kaggle_api_extended import KaggleApi

import run_remaining_20261026 as run
from api_deadline import read_with_deadline
from data_pipeline import file_sha
from inspect_output_inventory import inspect
from record_audits_20261026 import log_events


def main():
    job = json.loads((run.ART / "hydrus_repair_v2_run_20261029.json").read_text())
    row = read_with_deadline(lambda: inspect(job), 90)
    assert row["matches_latest_version"] and row["version"] == 2
    log = run.ART / "hydrus_diagnostic_v2_20261029.log"
    events = log_events(log)
    tasks = [r for r in events if r["stage"] == "diagnostic_task_complete"]
    assert {r["instance_id"] for r in tasks} == {f"http-apis__hydrus-{i}" for i in (590, 591, 593)}
    summary = []
    for task in tasks:
        summary.append(
            {
                "instance_id": task["instance_id"],
                "elapsed_seconds": task["elapsed_seconds"],
                "empty_fail_to_pass_all_failed": task["empty"]["fail_to_pass_all_failed"],
                "gold_resolved": task["gold"]["resolved"],
                "gold_returncode": task["gold"]["returncode"],
                "gold_test_count": len(task["gold"]["tests"]),
            }
        )
    outcome = {
        "at_jst": run.chain.now(),
        "observation": row,
        "log": {"path": str(log), "sha256": file_sha(log)},
        "diagnostic_complete_in_log": any(r["stage"] == "diagnostic_complete" for r in events),
        "tasks_from_log": summary,
        "saved_proof_verified": False,
        "last_resource_observation": next(
            (r for r in reversed(events) if r["stage"] == "diagnostic_resources"), None
        ),
        "cancellation_direct_cause": "unconfirmed",
        "additional_retry_authorized": False,
        "teacher_examples_generated": 0,
    }
    if row.get("output_inventory", {}).get("files"):
        api = KaggleApi()
        api.authenticate()
        proof, sha = read_with_deadline(
            lambda: run.chain.repair.fetch_json(
                api,
                job["kernel"],
                2,
                "artifacts/hydrus_diagnostic/diagnostic.json",
                run.ART / "hydrus_repair_v2_output_20261029",
            ),
            90,
        )
        outcome.update(saved_proof_verified=True, proof_sha256=sha, proof=proof)
    path = run.ART / "hydrus_v2_outcome_20261029.json"
    run.execution.save(path, outcome)
    print(
        json.dumps(
            {
                "path": str(path),
                "state": row["version_status"],
                "tasks": summary,
                "published_files_present": bool(row.get("output_inventory", {}).get("files")),
                "saved_proof_verified": outcome["saved_proof_verified"],
            }
        )
    )


if __name__ == "__main__":
    main()
