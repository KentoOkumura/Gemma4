"""Extract cancellation evidence and task setup commands without running task code."""

import json

import run_corpus_four_20261025 as run


def main():
    observation = json.loads(
        (run.ART / "corpus_four_observation_cancellation_20261025.json").read_text()
    )
    inventory = json.loads((run.ART / "corpus_four_cancel_inventory_20261025.json").read_text())
    cancelled = observation["jobs"]["data_worker_005"]
    assert cancelled["version"] == cancelled["after"]["version"] == 8
    assert cancelled["after"]["status"]["status"] == "CANCEL_ACKNOWLEDGED"
    assert not inventory["observation"]["output_inventory"]["files"]
    assert not inventory["observation"]["output_inventory"]["has_more"]
    prior_path = run.ART / "worker001_v5_cancellation_assessment_20261025.json"
    prior = json.loads(prior_path.read_text())
    tasks = {}
    with (run.ART / "external_inputs/tasks.jsonl").open() as stream:
        for line in stream:
            task = json.loads(line)
            if task["instance_id"] in {"http-apis__hydrus-590", "http-apis__hydrus-591"}:
                tasks[task["instance_id"]] = task
    run.old.chain.repair.execution.save(run.ART / "corpus_four_cancel_tasks_20261025.json", tasks)
    result = {
        "at_jst": observation["finished_at_jst"],
        "jobs": {
            kind: {
                "version": row["version"],
                "status": row["after"]["status"],
                "new_task_results_in_log": row["log"]["task_result_count"],
                "teacher_examples_in_log": row["log"]["teacher_examples"],
                "log_path": row["log"]["path"],
                "log_sha256": row["log"]["sha256"],
                "last_events": row["last_events"],
            }
            for kind, row in observation["jobs"].items()
        },
        "cancelled_output_inventory": inventory["observation"]["output_inventory"],
        "cancelled_job": {
            "worker": "data_worker_005",
            "version": 8,
            "failure_message": cancelled["after"]["status"]["failureMessage"],
            "unsaved_log_task_results": cancelled["log"]["task_result_count"],
            "unsaved_log_teacher_examples": cancelled["log"]["teacher_examples"],
            "published_output_files": 0,
            "verified_recoverable_new_tasks": 0,
            "counts_added_to_total": False,
            "last_task": "http-apis__hydrus-590",
            "last_stage": "task_install",
            "direct_cancellation_cause": "unconfirmed; backend gives no further cause",
            "cancellation_initiator": "unconfirmed",
            "diagnostic_limit": (
                "command stdout/stderr are buffered until completion; "
                "no published installation.json or resource telemetry"
            ),
            "prior_cancellation_evidence": str(prior_path),
            "prior_last_event": prior["last_event"],
            "same_repository_as_prior_cancellation": True,
            "same_repository_is_cause_proof": False,
            "additional_retry_authorized": False,
        },
        "retained_processed_issues": 3107,
        "retained_teacher_examples": 1301,
        "observation_evidence": str(run.ART / "corpus_four_observation_cancellation_20261025.json"),
        "output_inventory_evidence": str(run.ART / "corpus_four_cancel_inventory_20261025.json"),
        "task_setup": {
            issue: {key: task.get(key) for key in ("repo", "base_commit", "install_config")}
            for issue, task in tasks.items()
        },
        "runner": observation["runner"],
        "locks": observation["locks"],
        "local_launcher_finished_normally": True,
        "worker001_files_config_state_unchanged": observation[
            "worker001_files_config_state_unchanged"
        ],
        "recurring_automation": "PAUSED",
        "remote_mutations": False,
    }
    assert (
        tasks["http-apis__hydrus-590"]["install_config"]
        == tasks["http-apis__hydrus-591"]["install_config"]
    )
    run.setup.assert_worker001_unchanged()
    run.old.chain.repair.execution.save(
        run.ART / "corpus_four_cancel_assessment_20261025.json", result
    )
    print(json.dumps(result["cancelled_job"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
