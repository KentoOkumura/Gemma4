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

import pytest
import yaml

EXP = Path(__file__).resolve().parents[1]
ROOT = EXP.parents[1]
SOURCE = EXP / "exp002_issue_reproduction_verification_inference.py"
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


def test_only_prompt_changes_and_zip_excludes_evaluation_inputs(tmp_path):
    files = NB["render_agent_files"](CONFIG)
    baseline = yaml.safe_load((EXP / "assets/budget_fit_config.yaml").read_text())
    assert (
        NB["sha256_file"](EXP / "assets/budget_fit_config.yaml")
        == CONFIG["comparison"]["parent_config_sha256"]
    )
    for name, text in files.items():
        digest = hashlib.sha256(text.encode()).hexdigest()
        assert digest == CONFIG["agent_files"]["file_sha256"][name]
        if name != "prompts/system.md":
            assert digest == baseline["reference"]["file_sha256"][name]
    assert files["prompts/system.md"] != baseline["agent"]["instruction"]
    directory, archive_path = NB["package_agent"](CONFIG, tmp_path)
    with zipfile.ZipFile(archive_path) as archive:
        assert set(archive.namelist()) == set(files)
        assert len(archive.namelist()) == 4
        assert all(archive.read(name) == (directory / name).read_bytes() for name in files)
        assert all("SECRET" not in text and "tasks.jsonl" not in text for text in files.values())
    assert "fastapi_14786" not in files["prompts/system.md"]


@pytest.mark.parametrize("field,value", [("temperature", 0.3), ("max_output_tokens", 16384)])
def test_changed_sampling_requires_contract_change(field, value):
    changed = yaml.safe_load((EXP / "config.yaml").read_text())
    changed["agent"]["sampling"][field] = value
    with pytest.raises(ValueError, match="contract change"):
        NB["render_agent_files"](changed)


def test_inference_task_has_no_answer_or_scoring_tests():
    task = Task("fake-1")
    safe = NB["inference_task"](task)
    assert safe.patch == safe.test_patch == ""
    assert safe.FAIL_TO_PASS == safe.PASS_TO_PASS == ()
    assert safe.problem_statement == task.problem_statement
    assert safe.hints_text == task.hints_text
    assert task.patch == "SECRET_GOLD"  # Verification still has the original task.


def test_offline_install_rejects_wrong_python_before_pip(monkeypatch):
    namespace = NB["install_offline_wheels"].__globals__
    monkeypatch.setitem(
        namespace, "sys", SimpleNamespace(version_info=SimpleNamespace(major=3, minor=13))
    )
    with pytest.raises(RuntimeError, match="requires Python 3.12; observed 3.13"):
        NB["install_offline_wheels"](CONFIG)


def test_wheelhouse_resolves_the_actual_attached_input_folder(tmp_path):
    changed = copy.deepcopy(CONFIG)
    changed["runtime"]["wheelhouse_dir"] = str(tmp_path / "missing_configured_path")
    attached = tmp_path / "inputs" / "different_mount_name"
    attached.mkdir(parents=True)
    for name in changed["runtime"]["official_wheels"]:
        (attached / name).write_bytes(b"fixture")
    assert NB["resolve_wheelhouse"](changed, tmp_path / "inputs") == attached.resolve()


def test_wheelhouse_rejects_missing_or_ambiguous_attached_inputs(tmp_path):
    changed = copy.deepcopy(CONFIG)
    changed["runtime"]["wheelhouse_dir"] = str(tmp_path / "missing_configured_path")
    with pytest.raises(FileNotFoundError, match="Expected one"):
        NB["resolve_wheelhouse"](changed, tmp_path)
    for folder in (tmp_path / "one", tmp_path / "two"):
        folder.mkdir()
        for name in changed["runtime"]["official_wheels"]:
            (folder / name).write_bytes(b"fixture")
    with pytest.raises(FileNotFoundError, match="Expected one"):
        NB["resolve_wheelhouse"](changed, tmp_path)


def test_wheelhouse_keeps_an_existing_configured_path(tmp_path):
    changed = copy.deepcopy(CONFIG)
    changed["runtime"]["wheelhouse_dir"] = str(tmp_path)
    for name in changed["runtime"]["official_wheels"]:
        (tmp_path / name).write_bytes(b"fixture")
    assert NB["resolve_wheelhouse"](changed, tmp_path / "unavailable_input_root") == tmp_path


def test_runtime_image_matches_archived_official_starter():
    metadata = json.loads(
        (
            ROOT / "docs/notebooks/gemma-4-developer-agent/"
            "ryanholbrook__getting-started-gemma-4-developer-agent/kernel-metadata.json"
        ).read_text()
    )
    runtime = CONFIG["runtime"]["kaggle"]["inference"]
    assert runtime["docker_image"] == metadata["docker_image"]
    assert runtime["docker_image_pinning_type"] == "original"
    assert CONFIG["runtime"]["required_python_version"] == "3.12"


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
    ) == (240, 28, 8, 80)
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

    def fresh(config):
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


def test_notebook_cells_and_config_have_no_added_sampling_seed():
    sampling = CONFIG["agent"]["sampling"]
    assert "seed" not in sampling and "top_k" not in sampling
    assert CONFIG["lineage"]["hypothesis_id"] == "HYP-20261009-01"
    assert CONFIG["lineage"]["backlog_candidate"] == "issue_reproduction_verification"
    assert "__file__" not in SOURCE.read_text()
    notebook = json.loads(
        (EXP / "exp002_issue_reproduction_verification_inference.ipynb").read_text()
    )
    for cell in notebook["cells"]:
        if cell["cell_type"] == "code":
            ast.parse("".join(cell["source"]))
    assert sum(cell["cell_type"] == "markdown" for cell in notebook["cells"]) >= 10
    assert (
        hashlib.sha256(CONFIG["agent"]["instruction"].encode()).hexdigest()
        == CONFIG["agent_files"]["file_sha256"]["prompts/system.md"]
    )


def test_parent_configuration_is_frozen_except_declared_instruction_changes():
    baseline = yaml.safe_load((EXP / "assets/budget_fit_config.yaml").read_text())
    for key in ("validation", "model", "reference", "reproducibility", "notes"):
        assert CONFIG[key] == baseline[key]
    baseline_runtime = copy.deepcopy(baseline["runtime"])
    # Pin the already approved wheel bytes after the upstream Dataset advanced.
    baseline_runtime["kaggle"]["inference"]["dataset_sources"] = [
        "kentookumura/exp002-gemma4-wheelhouse-v29"
    ]
    baseline_runtime["wheelhouse_dir"] = (
        "/kaggle/input/datasets/kentookumura/exp002-gemma4-wheelhouse-v29"
    )
    current_runtime = copy.deepcopy(CONFIG["runtime"])
    # The new CPU rescore has its own contract and never changes generation settings.
    current_runtime.pop("rescore")
    current_runtime["kaggle"].pop("rescore")
    input_check = current_runtime["kaggle"].pop("input_check")
    assert input_check == {
        "enable_gpu": False,
        "machine_shape": None,
        "dataset_sources": ["kentookumura/exp002-gemma4-wheelhouse-v29"],
        "model_sources": [],
    }
    assert current_runtime == baseline_runtime
    before_agent = copy.deepcopy(baseline["agent"])
    after_agent = copy.deepcopy(CONFIG["agent"])
    before = before_agent.pop("instruction")
    after = after_agent.pop("instruction")
    assert before_agent == after_agent
    for prompt in (before, after):
        assert "By your 12th tool call you must have edited a source file." in prompt
        assert "Do not start new exploration after your 20th tool call." in prompt

    # Remove only the approved verification/submission span and the two dependent
    # verification phrases. Everything else, including search/edit policy, must match.
    def without_verification(prompt):
        start = prompt.index("### 3.")
        end = prompt.index("## Budget:")
        return prompt[:start] + prompt[end:]

    after = after.replace(
        "verify the stated issue behavior and a targeted test, and submit.",
        "verify with a targeted test, and submit.",
    )
    after = after.replace(
        "- After your edit: rerun the same issue check and the nearest targeted test "
        "(or record the fallback), a correction if needed, then `submit_patch`.",
        "- After your edit: one compile check or one targeted test, a correction if needed, "
        "then `submit_patch`.",
    )
    after = after.replace(
        "- Before applying the source edit, perform the pre-edit issue check in Step 3 "
        "when feasible.\n",
        "",
    )
    assert without_verification(after) == without_verification(before)


def test_prompt_keeps_fallback_and_prevents_false_reproduction_claims():
    prompt = CONFIG["agent"]["instruction"]
    for rule in (
        "explicitly stated in the problem statement",
        "BEFORE editing",
        "SAME check AFTER editing",
        "expected value unchanged",
        "environment failure, not reproduction",
        "do not claim a valid before/after comparison",
        "nearest existing targeted test",
        "Successful reproduction is not required",
        "Do not create reproduction scripts",
        "Do not modify tests or test runner configuration",
        "had only a post-edit result",
        "Do not treat assertion success as official grading success",
    ):
        assert rule in prompt


def test_changed_tools_limits_or_prompt_require_updated_contract():
    for section, field, value in (
        ("evaluation", "max_tool_calls", 29),
        ("sampling", "top_p", 0.9),
    ):
        changed = copy.deepcopy(CONFIG)
        changed["agent"][section][field] = value
        with pytest.raises(ValueError, match="contract change"):
            NB["render_agent_files"](changed)
    changed = copy.deepcopy(CONFIG)
    changed["agent"]["tools"].append("extra_tool")
    # Even rewriting the new file hash cannot bypass the non-prompt parent guard.
    changed["agent_files"]["file_sha256"]["agent.yaml"] = hashlib.sha256(
        (
            "name: swe_agent\nmodel: "
            + changed["model"]["name"]
            + "\ninstruction: !include prompts/system.md\ntools:\n"
            + "".join(f"  - {tool}\n" for tool in changed["agent"]["tools"])
            + "generate_content_config: !include configs/sampling.yaml\n"
        ).encode()
    ).hexdigest()
    with pytest.raises(ValueError, match="Non-prompt file"):
        NB["render_agent_files"](changed)
    changed = copy.deepcopy(CONFIG)
    changed["agent"]["instruction"] += "Unexpected policy change"
    with pytest.raises(ValueError, match="contract change"):
        NB["render_agent_files"](changed)
