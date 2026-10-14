from __future__ import annotations

import asyncio
import dataclasses
import json
import runpy
import sys
import types
import xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

EXP = Path(__file__).resolve().parents[1]


ROOT = EXP.parents[1]


SOURCE = EXP / "exp003_v19_reference_reproduction_inference.py"


NB = runpy.run_path(str(SOURCE), run_name="budget_fit_test")


CONFIG = yaml.safe_load((EXP / "config.yaml").read_text())


@dataclasses.dataclass
class Task:
    instance_id: str
    repo: str = "org/repo"
    base_commit: str = "base"
    problem_statement: str = "Fix the source"
    hints_text: str = "Allowed hint"
    patch: str = "SECRET_GOLD"
    test_patch: str = "SECRET_TEST"
    FAIL_TO_PASS: tuple = ("secret_test",)
    PASS_TO_PASS: tuple = ("secret_other_test",)


def result(task, **kwargs):
    return dict(
        instance_id=task.instance_id, repo=task.repo, state="finished", resolved=False, **kwargs
    )


def terminal(output, task, value, mode="agent", attempt=1):
    directory = NB["attempt_dir"](output, task.instance_id, mode, attempt)
    directory.mkdir(parents=True, exist_ok=True)
    NB["atomic_json"](directory / "result.json", value)
    return directory


def fake_module(monkeypatch, name, **members):
    module = types.ModuleType(name)
    module.__dict__.update(members)
    monkeypatch.setitem(sys.modules, name, module)
    return module


def test_inference_task_has_no_answer_or_scoring_tests():
    task = Task("fake-1")
    safe = NB["inference_task"](task)
    assert safe.patch == safe.test_patch == ""
    assert safe.FAIL_TO_PASS == safe.PASS_TO_PASS == ()
    assert safe.problem_statement == task.problem_statement
    assert safe.hints_text == task.hints_text
    assert task.patch == "SECRET_GOLD"  # Verification still has the original task.


def test_rescore_verifies_the_saved_patch_without_generating_an_answer(monkeypatch, tmp_path):
    rescore = runpy.run_path(
        str(EXP / "exp003_v19_reference_reproduction_rescore.py"), run_name="rescore_verify"
    )
    task, manager = Task("saved-task"), object()
    captured = []
    fake_module(
        monkeypatch,
        "swegemma.deduplication",
        resolve_task_snapshot_paths=lambda *args: ("snapshot", "base", "delta"),
    )

    class Verified:
        def model_dump(self, **kwargs):
            return {
                "agent_patch": "saved source patch",
                "resolved": True,
                "test_output": "1 passed",
                "test_exit_code": 0,
                "error_message": None,
            }

    async def verify(docker, config, original_task, snapshot, **kwargs):
        assert docker is manager and original_task is task and snapshot == "snapshot"
        captured.append(kwargs["agent_patch"])
        assert kwargs["base_snapshot_path"] == "base" and kwargs["patch_path"] == "delta"
        return Verified()

    fake_module(monkeypatch, "swegemma.harness.verification", verify_task=verify)
    context = rescore["rescore_one"].__globals__
    monkeypatch.setitem(
        context, "make_eval_config", lambda *args: SimpleNamespace(snapshots_dir=tmp_path)
    )
    monkeypatch.setitem(
        context, "make_recording_evaluator", lambda *args: SimpleNamespace(docker=manager)
    )
    actual = rescore["rescore_one"](CONFIG, task, "saved source patch", tmp_path, tmp_path)
    assert captured == ["saved source patch"] and actual["agent_patch"] == "saved source patch"
    assert (
        task.patch == "SECRET_GOLD"
        and (tmp_path / "agent.patch").read_text() == "saved source patch"
    )


def test_pydantic_matrix_retains_actual_passes_without_changing_raw_reports():
    reports = pydantic_reports()
    original = dict(reports)
    merged = ET.fromstring(NB["merge_pydantic_junit"](reports, pydantic_policy()))
    assert reports == original
    assert [case.get("name") for case in merged.iter("testcase")] == ["test_v1", "test_v2"]
    assert not list(merged.iter("skipped"))
    assert all(suite.get("tests") == "1" for suite in merged.iter("testsuite"))


@pytest.mark.parametrize(
    "defect",
    [
        "missing_environment",
        "all_skip",
        "failure",
        "suite_error",
        "unpaired_skip",
        "wrong_reason",
        "malformed",
    ],
)
def test_pydantic_matrix_rejects_incomplete_or_failed_tests(defect):
    reports = pydantic_reports()
    if defect == "missing_environment":
        del reports["default"]
    elif defect == "all_skip":
        reports["default"] = reports["default"].replace(
            '<testcase classname="tests.compat" name="test_v2"/>',
            '<testcase classname="tests.compat" name="test_v2"><skipped/></testcase>',
        )
    elif defect == "failure":
        reports["default"] = reports["default"].replace(
            '<testcase classname="tests.compat" name="test_v2"/>',
            '<testcase classname="tests.compat" name="test_v2"><failure/></testcase>',
        )
    elif defect == "suite_error":
        reports["default"] = reports["default"].replace('errors="0"', 'errors="1"')
    elif defect == "unpaired_skip":
        reports["default"] = reports["default"].replace('name="test_v2"', 'name="test_other"')
    elif defect == "wrong_reason":
        reports["default"] = reports["default"].replace("requires Pydantic v1", "different reason")
    else:
        reports["default"] = "<broken"
    with pytest.raises((ValueError, ET.ParseError)):
        NB["merge_pydantic_junit"](reports, pydantic_policy())


def test_primary_denominator_includes_errors_interruptions_and_unattempted(tmp_path):
    tasks = [Task(f"fake-{i}", repo="repo/a" if i < 3 else "repo/b") for i in range(5)]
    terminal(tmp_path, tasks[0], {**result(tasks[0]), "resolved": True})
    terminal(tmp_path, tasks[1], {**result(tasks[1]), "state": "error"})
    NB["begin_attempt"](tmp_path, tasks[2])
    # Successful retry must not replace the interrupted first attempt.
    retry = NB["begin_attempt"](tmp_path, tasks[2])
    NB["atomic_json"](retry / "result.json", {**result(tasks[2]), "resolved": True})
    terminal(tmp_path, tasks[3], result(tasks[3], outcome="empty_patch"))
    summary = NB["aggregate_results"](tasks, tmp_path)
    assert summary["denominator"] == 5
    assert summary["resolved"] == 1
    assert summary["resolution_rate"] == 1 / 5
    assert summary["states"] == {"finished": 2, "error": 1, "interrupted": 1, "unattempted": 1}
    assert summary["by_repo"]["repo/a"]["denominator"] == 3
    assert summary["by_repo"]["repo/a"]["resolved"] == 1
    assert NB["primary_record"](tmp_path, tasks[2])["state"] == "interrupted"


def test_checkpoint_resume_keeps_partial_evidence_and_rejects_changed_content(tmp_path):
    previous, current = tmp_path / "previous", tmp_path / "current"
    contract = {"tasks_sha256": "task-content", "config_sha256": "config", "model": "model"}
    NB["initialize_checkpoint"](previous, contract)
    task = Task("fake-1")
    directory = NB["begin_attempt"](previous, task)
    NB["seal_checkpoint"](previous)
    # A forcibly terminated process may leave newer log/patch files than the last seal.
    (directory / "agent.patch").write_text("partial source edit")
    (directory / "log.txt").write_text("partial log")
    NB["initialize_checkpoint"](current, contract, previous)
    assert NB["primary_record"](current, task)["state"] == "interrupted"
    assert (
        NB["attempt_dir"](current, task.instance_id) / "agent.patch"
    ).read_text() == "partial source edit"
    with pytest.raises(ValueError, match="manifest mismatch"):
        NB["initialize_checkpoint"](
            tmp_path / "changed", {**contract, "model": "different"}, previous
        )
    NB["atomic_json"](directory / "result.json", result(task))
    NB["seal_checkpoint"](previous)
    (directory / "agent.patch").write_text("tampered")
    with pytest.raises(ValueError, match="content mismatch"):
        NB["initialize_checkpoint"](tmp_path / "tampered", contract, previous)


def test_failed_verification_keeps_generated_patch(tmp_path):
    task = Task("fake-1")
    directory = NB["begin_attempt"](tmp_path, task)
    (directory / "agent.patch").write_text("generated source patch")
    try:
        raise RuntimeError("verification setup failed")
    except RuntimeError as error:
        NB["save_exception"](directory, task, error)
    saved = NB["primary_record"](tmp_path, task)
    assert saved["agent_patch"] == "generated source patch"
    assert saved["resolved"] is False


def test_run_sync_inside_notebook_event_loop():
    async def plus_one(value):
        return value + 1

    async def notebook():
        return NB["run_sync"](plus_one, 2)

    assert asyncio.run(notebook()) == 3


def test_eval_config_passes_fixed_limits_to_official_api(monkeypatch, tmp_path):
    class CapturedConfig:
        def __init__(self, **kwargs):
            self.__dict__.update(kwargs)

    fake_module(
        monkeypatch, "google.adk.agents.context_cache_config", ContextCacheConfig=CapturedConfig
    )
    fake_module(monkeypatch, "google.adk.apps._configs", EventsCompactionConfig=CapturedConfig)
    limits, constraints = object(), object()
    fake_module(
        monkeypatch,
        "swegemma.config",
        EvalConfig=CapturedConfig,
        build_submission_limits=lambda: (limits, constraints),
    )
    config = NB["make_eval_config"](
        CONFIG, "model-registry", "adapters", tmp_path / "agent", tmp_path
    )
    assert config.models == "model-registry"
    assert config.limits is limits and config.generation_constraints is constraints
    assert (
        config.timeout_seconds,
        config.max_tool_calls,
        config.max_time_minutes,
        config.max_turns,
    ) == (300, 100, 7.5, 120)
    assert config.sandbox == "subprocess" and config.concurrency == 1
    assert vars(config.events_compaction_config) == CONFIG["runtime"]["events_compaction"]


def test_recording_runner_sanitizes_task_and_saves_before_verification(monkeypatch, tmp_path):
    captured = {}

    class OfficialManager:
        def __init__(self, **kwargs):
            self._sandboxes = {}

        def stop(self, sandbox_id):
            shutil_path = self._sandboxes.pop(sandbox_id)["tmp"]
            for path in shutil_path.iterdir():
                path.unlink()

    class OfficialEvaluator:
        def __init__(self, config):
            self.config = config

        async def _run_agent_sandbox(self, task, *args, **kwargs):
            captured["task"] = task
            return "generated patch", None, "trace"

    def save_trace(trace, directory, instance_id):
        (Path(directory) / "trace.json").write_text(trace)

    fake_module(monkeypatch, "swegemma.evaluate", Evaluator=OfficialEvaluator)
    fake_module(monkeypatch, "swegemma.sandbox", SubprocessManager=OfficialManager)
    fake_module(monkeypatch, "swegemma.harness.verification", save_trace_artifact=save_trace)
    evaluator = NB["make_recording_evaluator"](
        SimpleNamespace(results_dir=tmp_path, harness=SimpleNamespace(command_timeout_seconds=240))
    )
    assert type(evaluator.docker).__name__ == "SubprocessManager"
    task = Task("fake-1")
    asyncio.run(evaluator._run_agent_sandbox(task, "snapshot", 1, 129))
    assert captured["task"].patch == captured["task"].test_patch == ""
    assert (tmp_path / "agent.patch").read_text() == "generated patch"
    assert (tmp_path / "trace.json").read_text() == "trace"
    sandbox_tmp = tmp_path / "sandbox_tmp"
    sandbox_tmp.mkdir()
    (sandbox_tmp / "_swegemma_junit_report.xml").write_text("<testsuites/>")
    evaluator.docker._sandboxes["id"] = {"tmp": sandbox_tmp}
    evaluator.docker.stop("id")
    assert (tmp_path / "junit/_swegemma_junit_report.xml").read_text() == "<testsuites/>"
    assert not list(sandbox_tmp.iterdir())


def test_gold_empty_use_fresh_verification_without_model_runner(monkeypatch, tmp_path):
    calls, sandboxes = [], []
    fake_module(
        monkeypatch,
        "swegemma.deduplication",
        resolve_task_snapshot_paths=lambda *args: ("snapshot", "base", "delta"),
    )

    class FakeResult:
        def model_dump(self, **kwargs):
            return dict(
                resolved=False,
                agent_patch="",
                test_output="test failed",
                test_exit_code=1,
                error_message=None,
            )

    async def verify(manager, config, task, snapshot, **kwargs):
        assert task.patch == "SECRET_GOLD" and task.test_patch == "SECRET_TEST"
        assert snapshot == "snapshot"
        assert kwargs["base_snapshot_path"] == "base"
        calls.append(kwargs["agent_patch"])
        return FakeResult()

    fake_module(monkeypatch, "swegemma.harness.verification", verify_task=verify)
    NB["check_environment_one"].__globals__["make_eval_config"] = lambda *args: SimpleNamespace(
        snapshots_dir=tmp_path
    )

    def fresh(config, repair_config=None, task=None):
        manager = object()
        sandboxes.append(manager)
        return SimpleNamespace(docker=manager)

    NB["check_environment_one"].__globals__["make_recording_evaluator"] = fresh
    try:
        for mode in ("gold", "empty"):
            directory = tmp_path / mode
            directory.mkdir()
            NB["check_environment_one"](
                CONFIG, Task("fake-1"), mode, "models", "adapters", "agent", directory
            )
        assert calls == ["SECRET_GOLD", ""]
        assert sandboxes[0] is not sandboxes[1]
    finally:
        NB["check_environment_one"].__globals__["make_eval_config"] = NB["make_eval_config"]
        NB["check_environment_one"].__globals__["make_recording_evaluator"] = NB[
            "make_recording_evaluator"
        ]


def test_metrics_preserve_user_status_and_submission_history(tmp_path):
    metrics = tmp_path / "metrics.json"
    NB["atomic_json"](
        metrics,
        {
            "status": "usable",
            "public_lb": 0.2,
            "submissions": {"123": {"public_lb": 0.2}},
            "evidence": {"existing": "keep"},
        },
    )
    NB["write_metrics"](
        metrics, CONFIG, tmp_path / "artifacts", {"resolution_rate": 0.1}, error="test error"
    )
    saved = json.loads(metrics.read_text())
    assert saved["status"] == "usable"
    assert saved["public_lb"] == 0.2 and saved["submissions"]["123"]["public_lb"] == 0.2
    assert saved["evidence"]["existing"] == "keep"
    assert saved["evidence"]["development_evaluation"]["error"] == "test error"


def test_server_log_survives_official_cleanup(tmp_path):
    class Server:
        log_path = str(tmp_path / "vllm-live.log")

        def stop(self):
            Path(self.log_path).unlink()

    server = Server()
    Path(server.log_path).write_text("server configuration and runtime errors")
    NB["stop_server_preserving_log"](server, tmp_path)
    assert (tmp_path / "vllm.log").read_text() == "server configuration and runtime errors"
    assert not Path(server.log_path).exists()


def pydantic_reports():
    def xml(body):
        return (
            '<testsuites><testsuite tests="2" failures="0" errors="0" skipped="1">'
            + body
            + "</testsuite></testsuites>"
        )

    return {
        "pydantic_v1": xml(
            '<testcase classname="tests.compat" name="test_v1"/>'
            '<testcase classname="tests.compat" name="test_v2">'
            '<skipped message="requires Pydantic v2"/></testcase>'
        ),
        "default": xml(
            '<testcase classname="tests.compat" name="test_v1">'
            '<skipped message="requires Pydantic v1"/></testcase>'
            '<testcase classname="tests.compat" name="test_v2"/>'
        ),
    }


def pydantic_policy():
    return {
        "profiles": ["pydantic_v1", "default"],
        "conditional_skips": {
            "tests/compat.py::test_v1": "requires Pydantic v1",
            "tests/compat.py::test_v2": "requires Pydantic v2",
        },
    }
