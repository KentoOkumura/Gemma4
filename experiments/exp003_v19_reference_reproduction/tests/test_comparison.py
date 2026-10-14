from __future__ import annotations

import copy
import hashlib
import json
import runpy
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

EXP = Path(__file__).resolve().parents[1]
CONFIG = yaml.safe_load((EXP / "config.yaml").read_text())
CPU = runpy.run_path(str(EXP / f"{EXP.name}_rescore.py"), run_name="cpu_tests")
PREP = runpy.run_path(str(EXP / "prepare_comparison_inputs.py"), run_name="prepare_tests")


def original(task, patch="", state="finished"):
    return {
        "instance_id": task.instance_id,
        "repo": task.repo,
        "agent_patch": patch,
        "agent_patch_sha256": hashlib.sha256(patch.encode()).hexdigest(),
        "original_state": state,
        "original_result_sha256": None,
    }


def payload(tasks):
    return {
        "schema_version": 1,
        "tasks_sha256": CONFIG["validation"]["tasks_sha256"],
        "variants": {
            name: {
                "provenance": {"primary_attempt": 1},
                "records": [
                    original(task, state="interrupted" if i else "finished")
                    for i, task in enumerate(tasks)
                ],
            }
            for name in CONFIG["comparison"]["variants"]
        },
    }


@pytest.mark.parametrize("defect", [None, "missing", "extra_gold", "patch", "order", "state"])
def test_comparison_input_retains_all_tasks_and_rejects_tampering(tmp_path, defect):
    tasks = [SimpleNamespace(instance_id=str(i), repo="org/repo") for i in range(3)]
    data = payload(tasks)
    rows = data["variants"]["v19"]["records"]
    if defect == "missing":
        rows.pop()
    if defect == "extra_gold":
        rows[0]["gold"] = "SECRET"
    if defect == "patch":
        rows[0]["agent_patch"] = "CHANGED"
    if defect == "order":
        rows.reverse()
    if defect == "state":
        rows[0]["original_state"] = "retry_selected"
    path = tmp_path / "comparison_patches.json"
    path.write_text(json.dumps(data))
    config = copy.deepcopy(CONFIG)
    config["comparison"].update(input_dir=str(tmp_path), input_sha256=CPU["sha256_file"](path))
    if defect:
        with pytest.raises(ValueError):
            CPU["load_comparison_input"](config, tasks)
    else:
        actual = CPU["load_comparison_input"](config, tasks)
        assert len(actual["variants"]["v19"]["records"]) == 3
        assert actual["variants"]["v19"]["records"][1]["original_state"] == "interrupted"


@pytest.mark.parametrize("layout", ["datasets/owner/comparison", "comparison"])
def test_comparison_input_mount_resolution_still_checks_content(tmp_path, layout):
    tasks = [SimpleNamespace(instance_id="task", repo="org/repo")]
    directory = tmp_path / layout
    directory.mkdir(parents=True)
    path = directory / "comparison_patches.json"
    path.write_text(json.dumps(payload(tasks)))
    config = copy.deepcopy(CONFIG)
    config["comparison"].update(
        input_dir=str(tmp_path / "missing"), input_sha256=CPU["sha256_file"](path)
    )
    assert CPU["load_comparison_input"](config, tasks, tmp_path) == payload(tasks)
    path.write_text("changed")
    with pytest.raises(ValueError, match="Comparison input changed"):
        CPU["load_comparison_input"](config, tasks, tmp_path)


def test_comparison_keeps_missing_results_in_denominator_and_checks_environment(tmp_path):
    tasks = [SimpleNamespace(instance_id=str(i), repo="org/repo") for i in range(3)]
    data = payload(tasks)
    for name in ("budget_fit", "v19"):
        directory = CPU["begin_attempt"](tmp_path / name, tasks[0])
        CPU["atomic_json"](
            directory / "result.json",
            {
                "instance_id": "0",
                "repo": "org/repo",
                "state": "finished",
                "resolved": name == "v19",
                "agent_patch": "",
            },
        )
    summary = CPU["paired_summary"](CONFIG, tasks, data, tmp_path)
    assert summary["denominator"] == 3 and summary["variants"]["v19"]["resolution_rate"] == 1 / 3
    assert summary["gained_ids"] == ["0"] and summary["lost_ids"] == []
    assert not summary["comparison_valid"] and not summary["execution_finished"]
    for task in tasks:
        for mode in ("gold", "empty"):
            directory = CPU["begin_attempt"](tmp_path / "environment", task, mode)
            CPU["atomic_json"](
                directory / "result.json",
                {
                    "instance_id": task.instance_id,
                    "repo": task.repo,
                    "state": "finished",
                    "resolved": mode == "gold",
                },
            )
    assert not CPU["paired_summary"](CONFIG, tasks, data, tmp_path)["comparison_valid"]


def test_preparation_uses_first_attempt_and_keeps_partial_and_missing(tmp_path):
    tasks = [SimpleNamespace(instance_id=str(i), repo="org/repo") for i in range(3)]
    contract = {
        "task_ids": ["0", "1", "2"],
        "tasks_sha256": "tasks",
        "agent_file_sha256": {"agent.yaml": "agent"},
        "config_sha256": "config",
        "source_sha256": "source",
    }
    CPU["initialize_checkpoint"](tmp_path, contract)
    first = CPU["begin_attempt"](tmp_path, tasks[0])
    (first / "agent.patch").write_text("first patch")
    CPU["atomic_json"](
        first / "result.json",
        {
            "instance_id": "0",
            "repo": "org/repo",
            "state": "finished",
            "resolved": False,
            "agent_patch": "first patch",
        },
    )
    retry = CPU["begin_attempt"](tmp_path, tasks[0])
    (retry / "agent.patch").write_text("successful retry")
    CPU["atomic_json"](
        retry / "result.json",
        {
            "instance_id": "0",
            "repo": "org/repo",
            "state": "finished",
            "resolved": True,
            "agent_patch": "successful retry",
        },
    )
    partial = CPU["begin_attempt"](tmp_path, tasks[1])
    CPU["seal_checkpoint"](tmp_path)
    (partial / "agent.patch").write_text("unfinished generated patch")
    result = PREP["extract_first_attempts"](
        tmp_path, [vars(t) for t in tasks], contract["agent_file_sha256"], "source"
    )
    assert [row["agent_patch"] for row in result["records"]] == [
        "first patch",
        "unfinished generated patch",
        "",
    ]
    assert [row["original_state"] for row in result["records"]] == [
        "finished",
        "interrupted",
        "unattempted",
    ]
    assert all(set(row) == set(original(tasks[0])) for row in result["records"])
    (first / "agent.patch").write_text("tampered")
    with pytest.raises(ValueError, match="Checkpoint changed"):
        PREP["extract_first_attempts"](
            tmp_path, [vars(t) for t in tasks], contract["agent_file_sha256"]
        )
