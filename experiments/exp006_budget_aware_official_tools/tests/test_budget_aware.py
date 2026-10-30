from __future__ import annotations

import ast
import asyncio
import copy
import dataclasses
import hashlib
import json
import runpy
import sys
import types
import zipfile
from pathlib import Path
from types import SimpleNamespace

import jupytext
import pytest
import yaml

EXP = Path(__file__).resolve().parents[1]
ROOT = EXP.parents[1]
SOURCE = EXP / f"{EXP.name}_inference.py"
NB = runpy.run_path(str(SOURCE), run_name="budget_aware_test")
CONFIG = yaml.safe_load((EXP / "config.yaml").read_text())


@dataclasses.dataclass
class Task:
    instance_id: str
    repo: str = "org/repo"
    problem_statement: str = "Fix source"
    hints_text: str = "Allowed hint"
    patch: str = "SECRET_GOLD"
    test_patch: str = "SECRET_TEST"
    FAIL_TO_PASS: tuple = ("secret_a",)
    PASS_TO_PASS: tuple = ("secret_b",)


def write_json(path, value):
    NB["atomic_json"](path, value)


def task_result(output, task, resolved=False, session="s1", seconds=2):
    directory = NB["begin_attempt"](output, task, session=session)
    write_json(
        directory / "result.json",
        {
            "instance_id": task.instance_id,
            "repo": task.repo,
            "state": "finished",
            "resolved": resolved,
            "agent_patch": "patch",
            "outcome": "resolved" if resolved else "unresolved",
        },
    )
    write_json(
        directory / "generation_timing.json",
        {
            "generation_pipeline_seconds": seconds,
            "generation_returned": True,
        },
    )
    write_json(
        directory / "timing.json",
        {
            "generation_pipeline_seconds": seconds,
            "verification_seconds": 3,
        },
    )
    return directory


def finish_session(output, session, seconds, missing=None):
    write_json(output / "sessions" / session / "started.json", {"session": session})
    write_json(
        output / "sessions" / session / "finished.json",
        {
            "session": session,
            "closed": True,
            "conservative_generation_seconds_observed": seconds,
            "missing_timing": missing or [],
        },
    )


def test_reference_zip_preserves_exactly_four_files(tmp_path):
    NB["validate_fixed_inputs"](CONFIG, EXP)
    directory, archive = NB["package_agent"](CONFIG, tmp_path)
    with zipfile.ZipFile(archive) as package:
        assert set(package.namelist()) == set(CONFIG["reference"]["file_sha256"])
        for name, digest in CONFIG["reference"]["file_sha256"].items():
            assert package.read(name) == (EXP / "assets/reference" / name).read_bytes()
            assert package.read(name) == (directory / name).read_bytes()
            assert hashlib.sha256(package.read(name)).hexdigest() == digest
    parent = yaml.safe_load((EXP / "assets/parent_config.yaml").read_text())
    assert [
        name
        for name, digest in CONFIG["reference"]["file_sha256"].items()
        if digest != parent["reference"]["file_sha256"][name]
    ] == ["prompts/system.md"]
    for key in ("tools", "evaluation", "sampling"):
        assert CONFIG["agent"][key] == parent["agent"][key]
    for key in ("vllm", "context_cache", "events_compaction", "evaluation_environment"):
        assert CONFIG["runtime"][key] == parent["runtime"][key]


@pytest.mark.parametrize("field,value", [("max_output_tokens", 4096), ("temperature", 0.3)])
def test_sampling_change_is_rejected(field, value):
    config = copy.deepcopy(CONFIG)
    config["agent"]["sampling"][field] = value
    with pytest.raises(ValueError, match="contract change"):
        NB["render_agent_files"](config)


def test_answer_fields_are_removed_and_original_task_retained():
    task = Task("one")
    safe = NB["inference_task"](task)
    assert safe.patch == safe.test_patch == ""
    assert safe.FAIL_TO_PASS == safe.PASS_TO_PASS == ()
    assert safe.problem_statement == task.problem_statement
    assert task.patch == "SECRET_GOLD"


def test_audited_implementation_and_historical_contract_match():
    parent = runpy.run_path(
        str(
            ROOT / "experiments/exp001_budget_fit_baseline/exp001_budget_fit_baseline_inference.py"
        ),
        run_name="parent_test",
    )
    assert NB["evaluation_source_sha"]() == parent["evaluation_source_sha"]()
    NB["validate_baseline_contract"](CONFIG, EXP)


@pytest.mark.parametrize(
    "field,value", [("verification_timeout_seconds", 240), ("baseline_resolved", 53)]
)
def test_historical_mismatch_is_rejected(field, value):
    config = copy.deepcopy(CONFIG)
    config["comparison"][field] = value
    with pytest.raises(ValueError, match="Historical"):
        NB["validate_baseline_contract"](config, EXP)


def test_first_attempt_cannot_be_repeated_and_missing_result_counts(tmp_path):
    first, second = Task("first"), Task("second")
    NB["begin_attempt"](tmp_path, first, session="s1")
    with pytest.raises(FileExistsError):
        NB["begin_attempt"](tmp_path, first, session="s2")
    summary = NB["aggregate_results"]([first, second], tmp_path)
    assert summary["denominator"] == 2 and summary["resolved"] == 0
    assert summary["states"] == {"interrupted": 1, "unattempted": 1}


def test_checkpoint_rejects_mutation_and_changed_contract(tmp_path):
    previous, resumed = tmp_path / "previous", tmp_path / "resumed"
    previous.mkdir()
    NB["initialize_checkpoint"](previous, {"source": "same"})
    task = Task("one")
    task_result(previous, task)
    finish_session(previous, "s1", 10)
    write_json(previous / "reused_environment_audit.json", {})
    NB["seal_checkpoint"](previous)
    with pytest.raises(ValueError, match="manifest mismatch"):
        NB["initialize_checkpoint"](resumed, {"source": "different"}, previous)
    NB["initialize_checkpoint"](resumed, {"source": "same"}, previous)
    NB["validate_resumed_tasks"](resumed, [task])
    assert NB["primary_record"](resumed, task)["state"] == "finished"
    assert (resumed / "sessions/s1/finished.json").exists()
    record = next((previous / "tasks").rglob("result.json"))
    record.write_text("{}")
    with pytest.raises(ValueError, match="content mismatch"):
        NB["validate_checkpoint"](previous)


def test_checkpoint_rejects_unknown_task_or_repeated_attempt(tmp_path):
    task_result(tmp_path, Task("one"))
    with pytest.raises(ValueError, match="unknown task"):
        NB["validate_resumed_tasks"](tmp_path, [Task("other")])
    directory = NB["attempt_dir"](tmp_path, "one", attempt=2)
    directory.mkdir()
    with pytest.raises(ValueError, match="repeated attempts"):
        NB["validate_resumed_tasks"](tmp_path, [Task("one")])


@pytest.mark.parametrize("failure", [False, True])
def test_only_grading_timeout_changes_and_generation_is_timed(monkeypatch, tmp_path, failure):
    scope = NB["make_candidate_evaluator"].__globals__
    config = SimpleNamespace(results_dir=tmp_path, timeout_seconds=240)
    evaluator = SimpleNamespace(config=config)

    async def generate(*args, **kwargs):
        assert evaluator.config.timeout_seconds == 240
        evaluator.generation_started, evaluator.generation_finished = 10, 20
        if failure:
            raise RuntimeError("generation failed")
        return "patch", "budget exhausted", None

    evaluator._run_agent_sandbox = generate
    monkeypatch.setitem(scope, "make_recording_evaluator", lambda *args: evaluator)
    monkeypatch.setitem(scope, "grading_config", lambda *args: SimpleNamespace(timeout_seconds=300))
    wrapped = NB["make_candidate_evaluator"](config, CONFIG, Task("one"))
    if failure:
        with pytest.raises(RuntimeError, match="generation failed"):
            asyncio.run(wrapped._run_agent_sandbox())
    else:
        assert asyncio.run(wrapped._run_agent_sandbox())[0] == "patch"
    assert config.timeout_seconds == 240 and wrapped.config.timeout_seconds == 300
    timing = NB["read_generation_timing"](tmp_path)
    assert timing["generation_pipeline_seconds"] == 10
    assert timing["generation_returned"] is not failure


def test_grading_config_passes_300_without_mutating_agent(monkeypatch):
    scope = NB["grading_config"].__globals__
    captured = []
    monkeypatch.setitem(scope, "make_eval_config", lambda config, *args: captured.append(config))
    evaluation = SimpleNamespace(
        models={}, adapter_manifest={}, submission_dir="agent", results_dir="out"
    )
    NB["grading_config"](CONFIG, evaluation)
    assert captured[0]["agent"]["evaluation"]["timeout_seconds"] == 300
    assert CONFIG["agent"]["evaluation"]["timeout_seconds"] == 240


def test_session_time_excludes_grading_includes_setup_and_overhead(monkeypatch, tmp_path):
    task = Task("one")
    task_result(tmp_path, task, seconds=2)
    monkeypatch.setattr(NB["save_session_timing"].__globals__["time"], "perf_counter", lambda: 120)
    row = NB["save_session_timing"](tmp_path, "s1", 100, 5, closed=True)
    assert row["verification_seconds"] == 3
    assert row["common_setup_seconds"] == 5
    assert row["other_overhead_seconds"] == 10
    assert row["conservative_generation_seconds_observed"] == 17
    summary = NB["generation_time_summary"](tmp_path, [task], 20)
    assert summary["conservative_generation_seconds"] == 17 and summary["within_budget"] is True


@pytest.mark.parametrize("seconds,expected", [(43200, True), (43201, False)])
def test_time_budget_is_cumulative_across_sessions(tmp_path, seconds, expected):
    tasks = [Task("one"), Task("two")]
    task_result(tmp_path, tasks[0], session="s1")
    task_result(tmp_path, tasks[1], session="s2")
    finish_session(tmp_path, "s1", 100)
    finish_session(tmp_path, "s2", seconds - 100)
    summary = NB["generation_time_summary"](tmp_path, tasks, 43200)
    assert summary["conservative_generation_seconds"] == seconds
    assert summary["within_budget"] is expected


@pytest.mark.parametrize("missing", ["generation", "session", "unattempted", "open_session"])
def test_missing_time_is_not_zero_or_success(tmp_path, missing):
    task = Task("one")
    directory = task_result(tmp_path, task)
    finish_session(tmp_path, "s1", 10)
    if missing == "generation":
        (directory / "generation_timing.json").unlink()
    elif missing == "session":
        (tmp_path / "sessions/s1/finished.json").unlink()
    elif missing == "unattempted":
        task = Task("other")
    else:
        (tmp_path / "sessions/s1/finished.json").rename(tmp_path / "sessions/s1/progress.json")
    summary = NB["generation_time_summary"](tmp_path, [task], 43200)
    assert summary["conservative_generation_seconds"] is None
    assert summary["within_budget"] is None and summary["missing_timing"]


@pytest.mark.parametrize("resolved,expected", [(54, False), (55, True)])
def test_full_historical_comparison_threshold_and_denominator(tmp_path, resolved, expected):
    reference = json.loads((EXP / CONFIG["comparison"]["paired_results"]).read_text())
    tasks = [Task(row["instance_id"], row["repo"]) for row in reference["pairs"]]
    for i, task in enumerate(tasks):
        task_result(tmp_path, task, i < resolved)
    finish_session(tmp_path, "s1", 1000)
    summary = NB["development_summary"](CONFIG, tasks, tmp_path, EXP)
    assert summary["denominator"] == 129
    comparison = summary["comparison"]
    assert comparison["primary"]["baseline_resolved"] == 54
    assert comparison["initial_success_condition_met"] is expected
    assert (
        len(comparison["primary"]["gained_ids"]) - len(comparison["primary"]["lost_ids"])
        == resolved - 54
    )
    assert sum(row["denominator"] for row in comparison["by_repo"].values()) == 129
    assert comparison["causal_improvement_claim_allowed"] is False


def test_partial_comparison_cannot_pass(tmp_path):
    reference = json.loads((EXP / CONFIG["comparison"]["paired_results"]).read_text())
    tasks = [Task(row["instance_id"], row["repo"]) for row in reference["pairs"]]
    for task in tasks[:55]:
        task_result(tmp_path, task, True)
    finish_session(tmp_path, "s1", 100)
    summary = NB["development_summary"](CONFIG, tasks, tmp_path, EXP)
    assert summary["resolved"] == 55 and summary["denominator"] == 129
    assert summary["comparison"]["initial_success_condition_met"] is None


def fake_module(monkeypatch, name, **members):
    module = types.ModuleType(name)
    module.__dict__.update(members)
    monkeypatch.setitem(sys.modules, name, module)
    return module


def test_recovery_grades_same_saved_patch_without_generation(monkeypatch, tmp_path):
    task = Task("one")
    directory = NB["begin_attempt"](tmp_path, task, session="original")
    (directory / "agent.patch").write_text("original-patch")
    write_json(
        directory / "generation.json",
        {"agent_patch": "original-patch", "error_message": "time budget"},
    )
    write_json(
        directory / "generation_timing.json",
        {
            "generation_pipeline_seconds": 100,
            "tool_calls": 28,
            "total_llm_calls": 17,
        },
    )
    assert NB["can_recover_scoring"](tmp_path, task)
    captured = []

    async def verify(*args, **kwargs):
        captured.append((args, kwargs))
        return object()

    fake_module(monkeypatch, "swegemma")
    fake_module(
        monkeypatch,
        "swegemma.deduplication",
        resolve_task_snapshot_paths=lambda *args: ("snapshot", None, None),
    )
    fake_module(monkeypatch, "swegemma.harness")
    fake_module(monkeypatch, "swegemma.harness.verification", verify_task=verify)
    scope = NB["recover_scoring"].__globals__
    monkeypatch.setitem(scope, "make_eval_config", lambda *args: None)
    monkeypatch.setitem(
        scope,
        "grading_config",
        lambda *args: SimpleNamespace(snapshots_dir="snapshots", timeout_seconds=300),
    )
    monkeypatch.setitem(
        scope, "make_recording_evaluator", lambda *args: SimpleNamespace(docker="manager")
    )
    monkeypatch.setitem(scope, "save_task_result", lambda *args: {"resolved": False})
    NB["recover_scoring"](CONFIG, task, {}, {}, "agent", tmp_path, "resumed")
    assert captured[0][1]["agent_patch"] == "original-patch"
    assert captured[0][0][1].timeout_seconds == 300
    assert captured[0][1]["agent_error"] == "time budget"
    assert (directory / "before_scoring_recovery.json").exists()
    assert not directory.with_name("attempt_002").exists()
    recovered = json.loads((directory / "result.json").read_text())
    assert recovered["tool_calls"] == 28 and recovered["total_llm_calls"] == 17


def test_exception_retains_partial_patch_timing_and_integrity(tmp_path):
    task = Task("one")
    directory = NB["begin_attempt"](tmp_path, task, session="s1")
    (directory / "agent.patch").write_text("partial-first-patch")
    write_json(
        directory / "generation_timing.json",
        {
            "generation_pipeline_seconds": 480,
            "tool_calls": 28,
        },
    )
    NB["save_exception"](directory, task, RuntimeError("interrupted"), state="interrupted")
    record = NB["primary_record"](tmp_path, task)
    assert record["state"] == "interrupted" and record["resolved"] is False
    assert record["agent_patch"] == "partial-first-patch"
    assert record["timing"]["generation_pipeline_seconds"] == 480
    assert record["tool_calls"] == 28
    assert record["evidence_sha256"]["agent.patch"] == record["agent_patch_sha256"]


def test_notebook_has_sections_is_self_contained_and_matches_source():
    py = jupytext.read(SOURCE)
    notebook = jupytext.read(SOURCE.with_suffix(".ipynb"))
    assert [(c.cell_type, c.source) for c in py.cells] == [
        (c.cell_type, c.source) for c in notebook.cells
    ]
    code = "\n".join(c.source for c in notebook.cells if c.cell_type == "code")
    compile(code, str(SOURCE), "exec")
    assert "__file__" not in code
    tree = ast.parse(code)
    imports = [n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)]
    assert not any(
        name and (name.startswith("experiments") or name == "settings") for name in imports
    )
    assert sum(c.cell_type == "markdown" for c in notebook.cells) >= 11
    assert "session_task_start_deadline" not in code
    assert "raw_call" not in code and "run_skill_script" not in code


def test_metrics_preserve_user_decisions(tmp_path):
    path = tmp_path / "metrics.json"
    write_json(path, {"status": "usable", "lb_public": 0.1})
    NB["write_metrics"](path, CONFIG, tmp_path, error="failure")
    result = json.loads(path.read_text())
    assert result["status"] == "usable" and result["lb_public"] == 0.1


def test_trace_response_tokens_are_not_prompt_plus_completion_tokens(tmp_path):
    write_json(
        tmp_path / "traces/trace_one.json",
        {
            "steps": [
                {
                    "metrics": {"prompt_tokens": 100, "completion_tokens": 10},
                    "tool_calls": [{"function_name": "read_file"}],
                },
                {
                    "metrics": {"prompt_tokens": 200, "completion_tokens": 20},
                    "tool_calls": [{"function_name": "edit_file"}],
                },
            ]
        },
    )
    diagnostic = NB["trace_diagnostics"](tmp_path)
    assert diagnostic["response_tokens"] == 30
    assert diagnostic["first_edit_request"] == 2


def test_finished_score_but_missing_timing_never_passes(tmp_path):
    reference = json.loads((EXP / CONFIG["comparison"]["paired_results"]).read_text())
    tasks = [Task(row["instance_id"], row["repo"]) for row in reference["pairs"]]
    for task in tasks:
        task_result(tmp_path, task, True)
    finish_session(tmp_path, "s1", 50000, missing=["interrupted_generation"])
    summary = NB["development_summary"](CONFIG, tasks, tmp_path, EXP)
    assert summary["comparison"]["generation_time"]["within_budget"] is False
    assert summary["comparison"]["initial_success_condition_met"] is None


def test_runtime_has_only_intended_inputs():
    runtime = CONFIG["runtime"]["kaggle"]["inference"]
    assert len(runtime["dataset_sources"]) == 3
    assert not any("resume" in source for source in runtime["dataset_sources"])
    assert runtime["machine_shape"] == "NvidiaL4" and runtime["enable_internet"] is False
    assert CONFIG["experiment"]["notebooks"] == ["inference", "submission"]
    submission = CONFIG["runtime"]["kaggle"]["submission"]
    assert submission["enable_gpu"] is False and submission["enable_internet"] is False
    assert submission["machine_shape"] is None
    assert submission["dataset_sources"] == submission["model_sources"] == []
    assert submission["kernel_sources"] == []
