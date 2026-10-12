from __future__ import annotations

import ast
import asyncio
import dataclasses
import hashlib
import json
import os
import re
import runpy
import subprocess
import sys
import types
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

from tests.test_support import require_saved_files

EXP = Path(__file__).resolve().parents[1]
ROOT = EXP.parents[1]
SOURCE = EXP / "exp001_budget_fit_baseline_inference.py"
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


def test_reference_contents_and_zip_are_identical(tmp_path):
    reference = ROOT / CONFIG["reference"]["notebook"]
    assert NB["sha256_file"](reference) == CONFIG["reference"]["notebook_sha256"]
    expected = None
    for cell in json.loads(reference.read_text())["cells"]:
        if cell["cell_type"] != "code":
            continue
        for node in ast.parse("".join(cell["source"])).body:
            if isinstance(node, ast.Assign) and any(
                isinstance(target, ast.Name) and target.id == "FILES" for target in node.targets
            ):
                expected = ast.literal_eval(node.value)
    assert NB["render_agent_files"](CONFIG) == expected
    directory, archive_path = NB["package_agent"](CONFIG, tmp_path)
    with zipfile.ZipFile(archive_path) as archive:
        assert len(archive.namelist()) == 4
        assert {name: archive.read(name).decode() for name in archive.namelist()} == expected
        assert all(archive.read(name) == (directory / name).read_bytes() for name in expected)
    # Public evaluation data and implementation source do not enter hidden submission.
    assert all("SECRET" not in text and "tasks.jsonl" not in text for text in expected.values())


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


def test_cpu_and_gpu_use_identical_environment_repair_functions():
    audit = runpy.run_path(str(EXP / "exp001_budget_fit_baseline_audit.py"), run_name="audit_test")
    assert NB["evaluation_source_sha"]() == audit["evaluation_source_sha"]()
    assert CONFIG["runtime"]["kaggle"]["audit"]["enable_gpu"] is False
    assert CONFIG["runtime"]["kaggle"]["audit"]["machine_shape"] is None
    with pytest.raises(RuntimeError, match="Complete and record the CPU"):
        fake_config = yaml.safe_load((EXP / "config.yaml").read_text())
        fake_config["runtime"]["evaluation_environment"]["audit_dir"] = None
        NB["reuse_environment_audit"](fake_config, None, [])


@pytest.mark.parametrize(
    "field",
    [
        "dependency_profiles",
        "task_dependency_profiles",
        "certificate_repair",
        "pydantic_matrix_tasks",
    ],
)
def test_reused_audit_rejects_changed_task_dependencies_and_grading_policy(
    monkeypatch, tmp_path, field
):
    module = fake_module(monkeypatch, "swegemma.harness.verification")
    harness = fake_module(monkeypatch, "swegemma.harness", verification=module)
    fake_module(monkeypatch, "swegemma", harness=harness)
    config = yaml.safe_load((EXP / "config.yaml").read_text())
    environment = config["runtime"]["evaluation_environment"]
    cache = tmp_path / "audit_cache.json"
    cache.write_text(json.dumps({"manifest": {"environment": dict(environment)}}))
    environment["audit_dir"] = str(tmp_path)
    environment["audit_sha256"] = hashlib.sha256(cache.read_bytes()).hexdigest()
    environment[field] = {"changed": "policy"}
    with pytest.raises(ValueError, match="differs from the CPU audit"):
        NB["reuse_environment_audit"](config, tmp_path, [])


def test_rescore_uses_the_same_repair_and_cpu_inputs():
    rescore = runpy.run_path(
        str(EXP / "exp001_budget_fit_baseline_rescore.py"), run_name="rescore_test"
    )
    assert rescore["evaluation_source_sha"]() == NB["evaluation_source_sha"]()
    metadata = CONFIG["runtime"]["kaggle"]["rescore"]
    assert metadata["enable_gpu"] is False and metadata["model_sources"] == []


def test_rescore_verifies_the_saved_patch_without_generating_an_answer(monkeypatch, tmp_path):
    rescore = runpy.run_path(
        str(EXP / "exp001_budget_fit_baseline_rescore.py"), run_name="rescore_verify"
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


@pytest.mark.parametrize("defect", [None, "duplicate_task", "patch_bytes", "extra_gold"])
def test_rescore_input_retains_empty_patches_and_rejects_changed_identity(tmp_path, defect):
    rescore = runpy.run_path(
        str(EXP / "exp001_budget_fit_baseline_rescore.py"), run_name="rescore_input"
    )
    tasks = [Task("one"), Task("two")]
    settings = {
        "input_dir": str(tmp_path),
        "source_kernel": "saved/kernel",
        "source_kernel_version": 2,
        "original_results_sha256": "original",
    }
    rows = [
        {
            "instance_id": task.instance_id,
            "repo": task.repo,
            "agent_patch": patch,
            "agent_patch_sha256": hashlib.sha256(patch.encode()).hexdigest(),
            "old_resolved": False,
            "old_outcome": "empty_patch" if not patch else "unresolved",
            "original_result_sha256": "result",
        }
        for task, patch in zip(tasks, ("", "source patch"), strict=True)
    ]
    payload = {
        "schema_version": 1,
        "tasks_sha256": "tasks",
        **{
            k: settings[k]
            for k in ("source_kernel", "source_kernel_version", "original_results_sha256")
        },
        "records": rows,
    }
    if defect == "duplicate_task":
        rows[1]["instance_id"] = "one"
    elif defect == "patch_bytes":
        rows[1]["agent_patch"] = "changed"
    elif defect == "extra_gold":
        rows[1]["gold_patch"] = "reference answer"
    file = tmp_path / "saved_patches.json"
    file.write_text(json.dumps(payload))
    settings["input_sha256"] = hashlib.sha256(file.read_bytes()).hexdigest()
    config = {
        "runtime": {"saved_patch_rescoring": settings},
        "validation": {"tasks_sha256": "tasks"},
    }
    if defect:
        with pytest.raises(ValueError):
            rescore["load_saved_patches"](config, tasks)
    else:
        loaded = rescore["load_saved_patches"](config, tasks)
        assert len(loaded["records"]) == 2 and loaded["records"][0]["agent_patch"] == ""
        file.write_text("modified after the source SHA was fixed")
        with pytest.raises(ValueError, match="input changed"):
            rescore["load_saved_patches"](config, tasks)


def test_rescore_summary_keeps_errors_in_the_original_denominator():
    rescore = runpy.run_path(
        str(EXP / "exp001_budget_fit_baseline_rescore.py"), run_name="rescore_summary"
    )
    old = [
        {"instance_id": "one", "agent_patch": "", "old_resolved": False},
        {"instance_id": "two", "agent_patch": "source patch", "old_resolved": True},
    ]
    new = [
        {
            "instance_id": "one",
            "agent_patch": "",
            "repo": "repo",
            "resolved": True,
            "state": "finished",
            "outcome": "resolved",
        },
        {
            "instance_id": "two",
            "agent_patch": "source patch",
            "repo": "repo",
            "resolved": False,
            "state": "error",
        },
    ]
    summary = rescore["rescoring_summary"](old, new, {"discriminating_ids": ["two"]}, 1.2)
    assert summary["denominator"] == 2 and summary["resolution_rate"] == 0.5
    assert summary["transitions"] == {"fail_to_pass": ["one"], "pass_to_fail": ["two"]}
    assert summary["gold_pass_empty_fail"] == {"denominator": 1, "resolved": 0}
    assert summary["execution_finished"] is False and summary["outcomes"]["error"] == 1


def test_agent_pytest_command_uses_the_sandbox_interpreter(monkeypatch, tmp_path):
    binary = tmp_path / "venv/bin"
    binary.mkdir(parents=True)
    (binary / "python3").symlink_to(sys.executable)

    class Manager:
        def __init__(self, **kwargs):
            self._sandboxes = {"sandbox": {"venv": tmp_path / "venv"}}

        def start(self):
            return "sandbox"

    class Evaluator:
        def __init__(self, config):
            pass

    fake_module(monkeypatch, "swegemma.sandbox", SubprocessManager=Manager)
    fake_module(monkeypatch, "swegemma.evaluate", Evaluator=Evaluator)
    evaluator = NB["make_recording_evaluator"](
        SimpleNamespace(results_dir=tmp_path, harness=SimpleNamespace(command_timeout_seconds=240)),
        CONFIG,
    )
    evaluator.docker.start()
    poison = tmp_path / "host-bin"
    poison.mkdir()
    host_pytest = poison / "pytest"
    host_pytest.write_text("#!/bin/sh\necho WRONG_HOST_INTERPRETER\nexit 99\n")
    host_pytest.chmod(0o755)
    command = subprocess.run(
        ["/bin/sh", "-c", "pytest --version"],
        env=dict(
            os.environ,
            PATH=f"{binary}:{poison}",
            PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",
            PYTHONPATH=str(Path(pytest.__file__).parent.parent),
        ),
        capture_output=True,
        text=True,
    )
    assert command.returncode == 0, command.stderr
    assert command.stdout.startswith("pytest ")
    assert "WRONG_HOST_INTERPRETER" not in command.stdout


def test_task_dependencies_do_not_load_http_fixture_packages_everywhere():
    settings = NB["dependency_profile_settings"](CONFIG)
    assert "pytest_httpbin.plugin" not in settings["default"]["plugins"]
    assert "pytest_httpbin.plugin" in settings["requests"]["plugins"]
    assert not any(req.startswith("httpbin==") for req in settings["default"]["requirements"])
    assert "Pygments==2.20.0" in settings["rich_modern"]["requirements"]
    assert "Pygments==2.13.0" not in settings["rich_modern"]["requirements"]
    assert "pydantic==1.10.24" in settings["pydantic_v1"]["requirements"]
    assert "Pygments==2.18.0" in settings["rich_218"]["requirements"]
    assert not any(req.startswith("sqlmodel==") for req in settings["pydantic_v1"]["requirements"])
    assert (
        NB["task_dependency_profile"](CONFIG, Task("requests_6757", repo="psf/requests"))
        == "requests"
    )
    assert NB["task_dependency_profile"](CONFIG, Task("fastapi_14186")) == "pydantic_v1"
    assert NB["task_dependency_profile"](CONFIG, Task("rich_3296")) == "rich_218"
    assert NB["task_dependency_profile"](CONFIG, Task("future-task")) == "default"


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


@pytest.mark.parametrize("defect", [None, "test_failure", "missing_junit"])
def test_grading_runs_both_pydantic_environments_and_keeps_raw_evidence(
    monkeypatch, tmp_path, defect
):
    @dataclasses.dataclass
    class ExecutionResult:
        status: str = "ok"
        stdout: str = "1 passed, 1 skipped"
        stderr: str = ""
        exit_code: int = 0
        duration_seconds: float = 0.1

    calls = []
    reports = pydantic_reports()
    report_name = "_swegemma_junit_0123456789ab.xml"
    sandbox_tmp = tmp_path / "sandbox_tmp"
    sandbox_tmp.mkdir()

    class OfficialManager:
        def __init__(self, **kwargs):
            self._sandboxes = {"id": {"tmp": sandbox_tmp, "workspace": tmp_path / "workspace"}}

        def exec(self, sandbox_id, command, *, timeout=None):
            profile = "pydantic_v1" if str(tmp_path / "pydantic_v1") in command else "default"
            if "-m pytest" not in command:
                return ExecutionResult(stdout='{"imports": {}, "dependencies": {}}')
            calls.append(profile)
            if not (defect == "missing_junit" and profile == "default"):
                (sandbox_tmp / report_name).write_text(reports[profile])
            return ExecutionResult(
                exit_code=1 if defect == "test_failure" and profile == "default" else 0
            )

    class OfficialEvaluator:
        def __init__(self, config):
            self.config = config

    fake_module(monkeypatch, "swegemma.evaluate", Evaluator=OfficialEvaluator)
    fake_module(monkeypatch, "swegemma.sandbox", SubprocessManager=OfficialManager)
    config = yaml.safe_load((EXP / "config.yaml").read_text())
    task = Task("fastapi_14186")
    policy = pydantic_policy()
    policy["test_patch_sha256"] = hashlib.sha256(task.test_patch.encode()).hexdigest()
    config["runtime"]["evaluation_environment"]["pydantic_matrix_tasks"] = {
        task.instance_id: policy
    }
    monkeypatch.setitem(
        NB["make_recording_evaluator"].__globals__,
        "REPAIRED_SITES",
        {name: tmp_path / name for name in policy["profiles"]},
    )
    evaluation = SimpleNamespace(
        results_dir=tmp_path, harness=SimpleNamespace(command_timeout_seconds=240)
    )
    evaluator = NB["make_recording_evaluator"](evaluation, config, task)
    actual = evaluator.docker.exec(
        "id", f"python3 -s -m pytest tests/compat.py --junitxml=/tmp/{report_name}"
    )
    assert calls == ["pydantic_v1", "default"]
    assert (actual.exit_code == 0) is (defect is None)
    assert (tmp_path / "junit_raw" / f"pydantic_v1_{report_name}").read_text() == reports[
        "pydantic_v1"
    ]
    if defect is None:
        assert (tmp_path / "junit_raw" / f"default_{report_name}").read_text() == reports["default"]
        assert not list(ET.parse(sandbox_tmp / report_name).getroot().iter("skipped"))
    assert (tmp_path / "pydantic_matrix.json").exists()


def test_client_certificate_repair_is_scoped_and_rejects_changed_fixture(tmp_path):
    config = yaml.safe_load((EXP / "config.yaml").read_text())
    policy = config["runtime"]["evaluation_environment"]["certificate_repair"]
    wheelhouse = tmp_path / "wheelhouse"
    wheelhouse.mkdir()
    replacement = b"fixed public test certificate"
    (wheelhouse / policy["source_file"]).write_bytes(replacement)
    config["runtime"]["evaluation_environment"]["wheelhouse_dir"] = str(wheelhouse)
    original = b"expired public test certificate"
    policy["original_sha256"] = hashlib.sha256(original).hexdigest()
    policy["replacement_sha256"] = hashlib.sha256(replacement).hexdigest()
    target = tmp_path / "workspace" / policy["target"]
    target.parent.mkdir(parents=True)
    target.write_bytes(original)
    other = target.parent.parent / "server/server.pem"
    other.parent.mkdir(parents=True)
    other.write_bytes(b"intentionally expired server")
    NB["repair_sandbox_certificate"](config, Task("other"), tmp_path / "workspace", tmp_path)
    assert target.read_bytes() == original
    NB["repair_sandbox_certificate"](
        config, Task("requests_6757"), tmp_path / "workspace", tmp_path
    )
    assert target.read_bytes() == replacement
    assert other.read_bytes() == b"intentionally expired server"
    target.write_bytes(b"unexpected fixture bytes")
    with pytest.raises(ValueError, match="pinned original"):
        NB["repair_sandbox_certificate"](
            config, Task("requests_6757"), tmp_path / "workspace", tmp_path
        )


@pytest.mark.parametrize(
    "case",
    ["allowed", "all_skip", "other_failure", "wrong_patch", "wrong_reason", "missing_required"],
)
def test_conditional_skip_preserves_official_junit_guards(monkeypatch, case):
    # Exercise the actual pinned verifier's pure JUnit functions, without its
    # unrelated model/runtime imports. The official fixture must remain strict.
    wheel = ROOT / "data/external/wheelhouse/swegemma-0.2.10-py3-none-any.whl"
    require_saved_files(wheel)
    with zipfile.ZipFile(wheel) as archive:
        tree = ast.parse(archive.read("swegemma/harness/verification.py"))
    names = {
        "_validate_junit_xml",
        "_node_matches_requirement",
        "_extract_test_functions_from_patch",
    }
    definitions = [
        node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in names
    ]
    namespace = {"re": re}
    exec(compile(ast.Module(body=definitions, type_ignores=[]), str(wheel), "exec"), namespace)
    fake_module(
        monkeypatch, "swegemma.harness.verification", **{name: namespace[name] for name in names}
    )
    patch = "+def test_traceback_finely_grained_missing():\n+def test_traceback_finely_grained():\n"
    policy = dict(CONFIG["runtime"]["evaluation_environment"]["conditional_skip"])
    policy["test_patch_sha256"] = hashlib.sha256(patch.encode()).hexdigest()
    reason = policy["reason"] if case != "wrong_reason" else "arbitrary skip"
    other = '<testcase name="test_traceback_finely_grained" />'
    attributes = 'tests="2" failures="0" errors="0" skipped="1"'
    if case == "all_skip":
        other = '<testcase name="test_traceback_finely_grained"><skipped/></testcase>'
        attributes = 'tests="2" failures="0" errors="0" skipped="2"'
    elif case == "other_failure":
        other = '<testcase name="test_traceback_finely_grained"><failure/></testcase>'
        attributes = 'tests="2" failures="1" errors="0" skipped="1"'
    elif case == "missing_required":
        other = '<testcase name="unrelated" />'
    if case == "wrong_patch":
        policy["test_patch_sha256"] = "0" * 64
    xml = (
        f"<testsuites><testsuite {attributes}>"
        '<testcase name="test_traceback_finely_grained_missing">'
        f'<skipped message="{reason}" /></testcase>{other}</testsuite></testsuites>'
    )
    original = namespace["_validate_junit_xml"]
    assert original(xml, (), (), patch)[0] is False
    actual = NB["conditional_skip_validation"](original, xml, (), (), patch, policy)
    assert actual[0] is (case == "allowed")


def test_offline_install_rejects_wrong_python_before_pip(monkeypatch):
    namespace = NB["install_offline_wheels"].__globals__
    monkeypatch.setitem(
        namespace, "sys", SimpleNamespace(version_info=SimpleNamespace(major=3, minor=13))
    )
    with pytest.raises(RuntimeError, match="requires Python 3.12; observed 3.13"):
        NB["install_offline_wheels"](CONFIG)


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


def test_notebook_cells_and_config_have_no_added_sampling_seed():
    sampling = CONFIG["agent"]["sampling"]
    assert "seed" not in sampling and "top_k" not in sampling
    assert CONFIG["lineage"]["hypothesis_id"] == "HYP-20261009-01"
    assert CONFIG["lineage"]["backlog_candidate"] == "budget_fit_baseline"
    assert "__file__" not in SOURCE.read_text()
    notebook = json.loads((EXP / "exp001_budget_fit_baseline_inference.ipynb").read_text())
    for cell in notebook["cells"]:
        if cell["cell_type"] == "code":
            ast.parse("".join(cell["source"]))
    assert sum(cell["cell_type"] == "markdown" for cell in notebook["cells"]) >= 10
    assert (
        hashlib.sha256(CONFIG["agent"]["instruction"].encode()).hexdigest()
        == CONFIG["reference"]["file_sha256"]["prompts/system.md"]
    )
