from __future__ import annotations

import copy
import hashlib
import json
import runpy
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

EXP = Path(__file__).resolve().parents[1]
NB = runpy.run_path(str(EXP / f"{EXP.name}_inference.py"), run_name="comparison_fixture")
COMPARE = runpy.run_path(str(EXP / "compare_runs.py"), run_name="comparison_test")["comparison"]


@pytest.fixture
def runs(tmp_path):
    exp = tmp_path / EXP.name
    exp.mkdir()
    for name in ("config.yaml", f"{EXP.name}_inference.py", f"{EXP.name}_control.py"):
        shutil.copy2(EXP / name, exp / name)
    shutil.copytree(EXP / "skill", exp / "skill")
    config = yaml.safe_load((exp / "config.yaml").read_text())
    # These fixtures exercise equal-budget comparisons, independent of the active run.
    config["candidate"]["evaluation"] = {
        "max_time_minutes": config["agent"]["evaluation"]["max_time_minutes"]
    }
    config["validation"]["denominator"] = 2
    (exp / "config.yaml").write_text(yaml.safe_dump(config))
    tasks = [
        SimpleNamespace(instance_id="one", repo="org/repo"),
        SimpleNamespace(instance_id="two", repo="org/repo"),
    ]
    paths = []
    for variant, suffix in zip(
        config["comparison"]["variants"], ("control", "inference"), strict=True
    ):
        root = tmp_path / variant
        root.mkdir()
        variant_config = copy.deepcopy(config)
        variant_config["comparison"]["active_variant"] = variant
        files = NB["render_variant_files"](variant_config, exp)
        contract = {
            "variant": variant,
            "common_contract": NB["common_contract"](config),
            "tasks_sha256": config["validation"]["tasks_sha256"],
            "task_ids": [t.instance_id for t in tasks],
            "agent_file_sha256": {
                n: hashlib.sha256(s.encode()).hexdigest() for n, s in files.items()
            },
            "source_sha256": NB["sha256_file"](exp / f"{EXP.name}_{suffix}.py"),
            "gpus": [{"name": "L4"}],
            "python": "3.12",
            "official_versions": {"swegemma": "0.2.10"},
            "installed_versions": {"example": "1"},
            "inputs": {"snapshots": "same"},
            "model": {"weights": "same"},
            "wheelhouse": {"wheels": "same"},
        }
        NB["initialize_checkpoint"](root, contract)
        for i, task in enumerate(tasks):
            directory = NB["begin_attempt"](root, task)
            patch = "+source fix\n"
            (directory / "agent.patch").write_text(patch)
            resolved = variant == "budget_fit" and i == 0 or variant != "budget_fit" and i == 1
            NB["atomic_json"](
                directory / "result.json",
                {
                    "instance_id": task.instance_id,
                    "repo": task.repo,
                    "state": "finished",
                    "resolved": resolved,
                    "agent_patch_sha256": NB["sha256_file"](directory / "agent.patch"),
                    "control_evidence": {"control_established": True},
                },
            )
            for mode in ("gold", "empty"):
                audit = NB["begin_attempt"](root, task, mode)
                NB["atomic_json"](
                    audit / "result.json",
                    {
                        "instance_id": task.instance_id,
                        "repo": task.repo,
                        "state": "finished",
                        "resolved": mode == "gold",
                        "reused_cpu_audit_sha256": config["runtime"]["evaluation_environment"][
                            "audit_sha256"
                        ],
                    },
                )
        NB["seal_checkpoint"](root)
        paths.append(root)
    return paths, exp, tasks


def test_pairing_keeps_first_attempt_and_reports_gains_and_losses(runs):
    paths, exp, tasks = runs
    later = NB["begin_attempt"](paths[0], tasks[1])
    NB["atomic_json"](
        later / "result.json",
        {"instance_id": "two", "repo": "org/repo", "state": "finished", "resolved": True},
    )
    NB["seal_checkpoint"](paths[0])
    result = COMPARE(*paths, exp)
    assert result["gained_ids"] == ["two"] and result["lost_ids"] == ["one"]
    assert result["resolved_delta"] == 0 and result["denominator"] == 2
    assert result["generation_conditions_equal"] and result["performance_interpretation_allowed"]


@pytest.mark.parametrize("change", ["model", "budget", "missing_first", "audit", "patch"])
def test_changed_conditions_or_missing_evidence_cannot_finalize_comparison(runs, change):
    paths, exp, tasks = runs
    directory = NB["attempt_dir"](paths[1], tasks[0].instance_id)
    if change in {"model", "budget"}:
        path = paths[1] / "manifest.json"
        manifest = json.loads(path.read_text())
        if change == "model":
            manifest["contract"]["model"] = {"different": "weights"}
        else:
            manifest["contract"]["common_contract"]["generation_limits"]["max_time_minutes"] = 7
        path.write_text(json.dumps(manifest))
    elif change == "missing_first":
        (directory / "started.json").unlink()
        NB["seal_checkpoint"](paths[1])
    elif change == "audit":
        audit = NB["attempt_dir"](paths[1], tasks[0].instance_id, "gold") / "result.json"
        row = json.loads(audit.read_text())
        row["resolved"] = False
        audit.write_text(json.dumps(row))
        NB["seal_checkpoint"](paths[1])
    else:
        (directory / "agent.patch").write_text("different fix\n")
    with pytest.raises(ValueError):
        COMPARE(*paths, exp)


def test_interrupted_first_attempt_stays_in_denominator_and_blocks_performance_claim(runs):
    paths, exp, tasks = runs
    directory = NB["attempt_dir"](paths[1], tasks[0].instance_id)
    (directory / "result.json").unlink()
    NB["seal_checkpoint"](paths[1])
    result = COMPARE(*paths, exp)
    assert result["denominator"] == 2
    assert result["pairs"][0]["candidate_state"] == "interrupted"
    assert not result["all_first_attempts_terminal"]
    assert not result["performance_interpretation_allowed"]


@pytest.mark.parametrize("failed_call", [True, False])
def test_model_without_controller_operations_remains_a_performance_failure(runs, failed_call):
    paths, exp, tasks = runs
    directory = NB["attempt_dir"](paths[1], tasks[1].instance_id)
    trace_dir = directory / "traces"
    trace_dir.mkdir()
    steps = (
        [
            {
                "tool_calls": [{"function_name": "run_skill_script", "arguments": {}}],
                "observation": {"error_code": "INVALID_ARGUMENTS"},
            }
        ]
        if failed_call
        else []
    )
    NB["atomic_json"](trace_dir / "trace_model.json", {"steps": steps})
    patch = directory / "agent.patch"
    patch.write_text("")
    result_path = directory / "result.json"
    row = json.loads(result_path.read_text())
    row.update(
        resolved=False,
        agent_patch_sha256=NB["sha256_file"](patch),
        control_evidence=NB["inspect_control_trace"](directory, 0),
    )
    NB["atomic_json"](result_path, row)
    NB["seal_checkpoint"](paths[1])
    result = COMPARE(*paths, exp)
    assert result["denominator"] == 2 and result["resolved_delta"] == -1
    assert result["gained_ids"] == [] and result["lost_ids"] == ["one"]
    assert not result["control_evidence_complete"]
    assert result["control_integrity_verified"] and result["performance_interpretation_allowed"]


@pytest.mark.parametrize("issue", ["counting", "bypass", "missing", "executor", "mixed_executor"])
def test_control_or_evidence_faults_still_block_performance_claim(runs, issue):
    paths, exp, tasks = runs
    result_path = NB["attempt_dir"](paths[1], tasks[0].instance_id) / "result.json"
    row = json.loads(result_path.read_text())
    if issue == "counting":
        row["control_evidence"]["counting_differences"] = ["Internal count differs"]
    elif issue == "bypass":
        row["control_evidence"]["potential_control_bypass_lines"] = ["+budget-control-state"]
    elif issue in {"executor", "mixed_executor"}:
        row["control_evidence"] = {
            "control_established": issue == "mixed_executor",
            "trace_sha256": {"trace.json": "recorded"},
            "internal_operations": int(issue == "mixed_executor"),
            "official_budgeted_calls": int(issue == "mixed_executor"),
            "script_requests": 1 + int(issue == "mixed_executor"),
            "counting_differences": [],
            "pre_execution_script_errors": {"NO_CODE_EXECUTOR": 1},
        }
    else:
        row.pop("control_evidence")
    NB["atomic_json"](result_path, row)
    NB["seal_checkpoint"](paths[1])
    result = COMPARE(*paths, exp)
    assert result["denominator"] == 2 and result["all_first_attempts_terminal"]
    assert not result["control_integrity_verified"]
    assert not result["performance_interpretation_allowed"]
