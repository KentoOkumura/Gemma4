"""The approved conditional retries must not consume active or unrelated runs."""

import copy
import importlib
from pathlib import Path

import pytest


@pytest.fixture
def retries(monkeypatch):
    root = Path(__file__).resolve().parents[3]
    monkeypatch.syspath_prepend(str(root / "studies/exp005_implementation"))
    return importlib.import_module("run_partition_retries_20261023")


@pytest.mark.parametrize("status", ["RUNNING", "QUEUED", "PENDING"])
def test_active_sources_remain_pending(retries, status):
    job = {"source_version": 2, "push_attempted": False}
    remote = {"latest_version": 2, "version": 2, "status": {"status": status}}
    assert retries.pending_source(job, remote)


@pytest.mark.parametrize(
    "change", ["already_attempted", "latest", "version", "complete", "cancelled"]
)
def test_retry_refuses_attempted_changed_or_unrelated_source(retries, change):
    job = {"source_version": 2, "push_attempted": False}
    remote = {"latest_version": 2, "version": 2, "status": {"status": "ERROR"}}
    if change == "already_attempted":
        job["push_attempted"] = True
    elif change == "latest":
        remote["latest_version"] = 3
    elif change == "version":
        remote["version"] = 1
    else:
        remote["status"]["status"] = "COMPLETE" if change == "complete" else "CANCEL_ACKNOWLEDGED"
    with pytest.raises(ValueError):
        retries.pending_source(job, remote)


def test_only_matching_failure_without_teacher_output_can_retry(retries):
    job = {"source_version": 1, "push_attempted": False}
    remote = {"latest_version": 1, "version": 1, "status": {"status": "ERROR"}}
    assert not retries.pending_source(job, remote)
    log = "select_corpus_partition(CONFIG, SPLIT, 4)\nValueError: corpus_partition_config_mismatch"
    inventory = {"files": [{"fileName": "config.yaml"}], "has_more": False}
    retries.validate_failure(log, inventory)


@pytest.mark.parametrize(
    "change", ["api500", "other_error", "result", "partition", "output", "more"]
)
def test_progress_unknown_error_or_output_requires_preservation_first(retries, change):
    log = "select_corpus_partition(CONFIG, SPLIT, 4)\nValueError: corpus_partition_config_mismatch"
    inventory = {"files": [], "has_more": False}
    if change == "api500":
        log = "Internal Server Error 500"
    elif change == "other_error":
        log = "ValueError: corpus_partition_proof_mismatch"
    elif change == "result":
        log += '\n{"stage": "task_result"}'
    elif change == "partition":
        log += '\n{"stage": "corpus_partition_verified"}'
    elif change == "output":
        inventory["files"] = [{"fileName": "artifacts/corpus/input_manifest.json"}]
    else:
        inventory["has_more"] = True
    with pytest.raises(ValueError):
        retries.validate_failure(log, inventory)


def resume_state(retries):
    return {
        "authorization": retries.AUTHORIZATION,
        "phase": "waiting_for_source_end",
        "jobs": {
            f"data_worker_{index:03d}": {
                "source_version": 2 if index == 4 else 1,
                "target_version": 3 if index == 4 else 2,
                "phase": "started" if index == 5 else "waiting_for_source_end",
                "push_attempted": index == 5,
                "version": 2 if index == 5 else None,
            }
            for index in range(1, 6)
        },
    }


def test_resume_preserves_spent_authorization_and_other_pending_targets(retries):
    state = resume_state(retries)
    previous = copy.deepcopy(state)
    retries.validate_resume(state)
    assert state == previous
    assert state["jobs"]["data_worker_005"]["push_attempted"]


@pytest.mark.parametrize(
    "change",
    [
        "authorization",
        "finished",
        "targets",
        "version",
        "dispatching",
        "pushed",
        "attempted_pending",
        "unspent_started",
    ],
)
def test_resume_refuses_uncertain_or_changed_authorizations(retries, change):
    state = resume_state(retries)
    job = state["jobs"]["data_worker_001"]
    if change == "authorization":
        state["authorization"] = "unapproved"
    elif change == "finished":
        state["phase"] = "all_five_started"
    elif change == "targets":
        del state["jobs"]["data_worker_004"]
    elif change == "version":
        job["target_version"] = 3
    elif change == "attempted_pending":
        job["push_attempted"] = True
    elif change == "unspent_started":
        job.update(phase="started", version=2)
    else:
        job.update(phase=change, push_attempted=True)
    with pytest.raises(ValueError):
        retries.validate_resume(state)
