"""Diagnostic instrumentation must preserve the original subprocess outcome."""

import ast
import importlib
import json
import subprocess
from pathlib import Path

import pytest


@pytest.fixture
def diagnostic(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    return importlib.import_module("hydrus_diagnostic")


def test_telemetry_preserves_command_and_result(diagnostic, tmp_path):
    expected = subprocess.CompletedProcess(["test"], 7, "out", "err")
    calls = []

    def original(argv, **kwargs):
        calls.append((argv, kwargs))
        return expected

    result = diagnostic.diagnostic_command(
        original, tmp_path, ["test"], timeout=240, capture_output=True, text=True, cwd="/tmp"
    )
    assert result is expected
    assert calls == [
        (["test"], {"timeout": 240, "capture_output": True, "text": True, "cwd": "/tmp"})
    ]
    receipt = json.loads((tmp_path / "commands.jsonl").read_text())
    assert receipt["returncode"] == 7


def test_telemetry_preserves_timeout(diagnostic, tmp_path):
    failure = subprocess.TimeoutExpired(["pytest"], 240, output="partial")

    def original(*_, **__):
        raise failure

    with pytest.raises(subprocess.TimeoutExpired) as caught:
        diagnostic.diagnostic_command(original, tmp_path, ["pytest"], timeout=240)
    assert caught.value is failure
    assert json.loads((tmp_path / "commands.jsonl").read_text())["timeout_expired"]


def test_diagnostic_keeps_worker_environment_and_timeouts():
    root = Path(__file__).resolve().parents[1]

    def definitions(name):
        return {
            n.name: n
            for n in ast.parse((root / name).read_text()).body
            if isinstance(n, (ast.FunctionDef, ast.ClassDef))
        }

    worker = definitions(root.name + "_data_worker_005.py")
    notebook = definitions(root.name + "_hydrus_diagnostic.py")
    for name in (
        "ExternalEnvironment",
        "install_task_offline",
        "verify_junit_report",
        "TaskDependencyInputs",
    ):
        assert ast.dump(worker[name], include_attributes=False) == ast.dump(
            notebook[name], include_attributes=False
        )
    original = notebook["original_task_command"]
    original.name = "run_task_command"
    assert ast.dump(original, include_attributes=False) == ast.dump(
        worker["run_task_command"], include_attributes=False
    )
