from __future__ import annotations

import copy
import runpy
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

EXP = Path(__file__).resolve().parents[1]
COMPARISON = runpy.run_path(str(EXP / "compare_parent.py"), run_name="comparison_test")
NB = COMPARISON["HELPERS"]
CONFIG = yaml.safe_load((EXP / "assets/issue_reproduction_config_v4.yaml").read_text())
PARENT = yaml.safe_load((EXP / "assets/budget_fit_config.yaml").read_text())


def saved_run(output, config, source_sha):
    tasks = [
        SimpleNamespace(instance_id=f"unknown-{index}", repo="org/repo") for index in range(129)
    ]
    contract = {
        "task_ids": [task.instance_id for task in tasks],
        "tasks_sha256": config["validation"]["tasks_sha256"],
        "config_sha256": COMPARISON["contract_config_sha"](config),
        "source_sha256": source_sha,
        "agent_file_sha256": config.get("agent_files", config["reference"])["file_sha256"],
        "gpus": [{"name": "NVIDIA L4", "memory_total_mib": 23034}] * 4,
        "python": "3.12.13",
        "official_versions": config["runtime"]["official_versions"],
        "installed_versions": {"stub": "1"},
        "inputs": {"snapshots": "same"},
        "wheelhouse": "same",
        "model": "same",
    }
    NB["initialize_checkpoint"](output, contract)
    return tasks, contract


def finish(output, task, resolved, state="finished", attempt=None):
    directory = NB["begin_attempt"](output, task)
    record = {
        "instance_id": task.instance_id,
        "repo": task.repo,
        "state": state,
        "resolved": resolved,
    }
    NB["atomic_json"](directory / "result.json", record)
    NB["seal_checkpoint"](output)
    return directory


def pair(tmp_path):
    parent, current = tmp_path / "parent", tmp_path / "current"
    tasks, contract = saved_run(parent, PARENT, CONFIG["comparison"]["parent_source_sha256"])
    saved_run(current, CONFIG, NB["sha256_file"](COMPARISON["SOURCE"]))
    NB["seal_checkpoint"](parent)
    NB["seal_checkpoint"](current)
    return parent, current, tasks, contract


def test_comparison_retains_denominator_missing_tasks_and_first_attempt(tmp_path):
    parent, current, tasks, _ = pair(tmp_path)
    finish(parent, tasks[0], False)
    finish(current, tasks[0], True)
    finish(parent, tasks[1], True)
    finish(current, tasks[1], False, state="error")
    finish(parent, tasks[2], True)
    NB["begin_attempt"](current, tasks[2])
    finish(current, tasks[2], True)  # attempt_002 must not replace interrupted attempt_001
    NB["seal_checkpoint"](current)
    report = COMPARISON["compare"](parent, current)
    assert report["denominator"] == 129
    assert report["parent_resolved"] == 2 and report["current_resolved"] == 1
    assert report["paired_counts"] == {"gained": 1, "lost": 1, "incomplete": 127}
    assert report["comparison_complete"] is False
    assert report["tasks"][2]["current_state"] == "interrupted"
    assert report["tasks"][0]["environment_checks"]["gold"]["current"]["state"] == "unattempted"


@pytest.mark.parametrize("field", ["model", "inputs", "installed_versions", "gpus", "task_ids"])
def test_different_or_missing_evaluation_conditions_are_rejected(tmp_path, field):
    parent, current, _, contract = pair(tmp_path)
    changed = copy.deepcopy(contract)
    if field == "task_ids":
        changed[field] = list(reversed(changed[field]))
    else:
        changed.pop(field)
    NB["atomic_json"](parent / "manifest.json", {"contract": changed})
    with pytest.raises(ValueError, match="conditions differ or are missing"):
        COMPARISON["compare"](parent, current)


def test_changed_config_source_and_tampered_first_attempt_are_rejected(tmp_path):
    parent, current, tasks, contract = pair(tmp_path)
    for field in ("config_sha256", "source_sha256"):
        NB["atomic_json"](parent / "manifest.json", {"contract": {**contract, field: "wrong"}})
        with pytest.raises(ValueError, match="does not match"):
            COMPARISON["compare"](parent, current)
    NB["atomic_json"](parent / "manifest.json", {"contract": contract})
    directory = finish(parent, tasks[0], True)
    (directory / "result.json").write_text("tampered")
    with pytest.raises(ValueError, match="content mismatch"):
        COMPARISON["compare"](parent, current)
