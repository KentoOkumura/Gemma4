"""The offline loader supplies identical bytes without weakening pytest acceptance."""

import copy
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

EXP = Path(__file__).resolve().parents[1]


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def fixture(tmp_path):
    helper = load_module("hydrus_offline_test", EXP / "hydrus_offline.py")
    plugin_path = EXP / "assets/hydrus_jsonld_pytest_plugin.py"
    plugin = load_module("hydrus_plugin_test", plugin_path)
    root = tmp_path / "vocabulary"
    root.mkdir()
    document = {"@context": {"name": "http://example.org/name"}}
    raw = json.dumps(document).encode()
    (root / "vocab.json").write_bytes(raw)
    url = "https://www.w3.org/ns/hydra/core"
    manifest = {
        "sources": {
            url: {
                "file": "vocab.json",
                "sha256": hashlib.sha256(raw).hexdigest(),
                "document_url": url,
                "content_type": "application/ld+json",
            }
        }
    }
    path = root / "manifest.json"
    path.write_text(json.dumps(manifest))
    task = {
        "instance_id": "http-apis__hydrus-593",
        "base_commit": "fixed",
        "install_config": {"test_cmd": "pytest -q -p no:cacheprovider test_original.py"},
    }
    policy = {
        "directory": str(root),
        "manifest_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "plugin": str(plugin_path),
        "plugin_sha256": hashlib.sha256(plugin_path.read_bytes()).hexdigest(),
        "tasks": {
            task["instance_id"]: {
                "base_commit": "fixed",
                "test_command": task["install_config"]["test_cmd"],
            }
        },
    }
    return helper, plugin, task, {"hydrus_offline_vocabulary": policy}, path, document


def test_loader_exact_document_and_independent_results(fixture):
    _, plugin, _, settings, path, document = fixture
    loader = plugin.frozen_loader(
        path, settings["hydrus_offline_vocabulary"]["manifest_sha256"], None
    )
    first = loader("https://www.w3.org/ns/hydra/core")
    assert first["document"] == document
    first["document"]["@context"].clear()
    assert loader("https://www.w3.org/ns/hydra/core")["document"] == document


def test_unregistered_url_is_not_networked_or_substituted(fixture):
    _, plugin, _, settings, path, _ = fixture

    class JsonLdError(Exception):
        def __init__(self, message, kind, **kwargs):
            super().__init__(message)
            self.kind, self.details = kind, kwargs

    loader = plugin.frozen_loader(
        path,
        settings["hydrus_offline_vocabulary"]["manifest_sha256"],
        SimpleNamespace(JsonLdError=JsonLdError),
    )
    with pytest.raises(JsonLdError) as caught:
        loader("https://unknown.example/context")
    assert caught.value.details["code"] == "loading document failed"


@pytest.mark.parametrize("changed", ["manifest", "document", "plugin", "base", "command"])
def test_mismatched_evidence_fails_before_test_start(fixture, tmp_path, changed):
    helper, _, task, settings, path, _ = fixture
    if changed == "manifest":
        path.write_text("{}")
    elif changed == "document":
        (path.parent / "vocab.json").write_text("{}")
    elif changed == "plugin":
        settings["hydrus_offline_vocabulary"]["plugin_sha256"] = "wrong"
    elif changed == "base":
        task["base_commit"] = "other"
    else:
        task["install_config"]["test_cmd"] = "pytest other.py"
    with pytest.raises(ValueError):
        helper.hydrus_test_environment(task, settings, {}, tmp_path / "output")


def test_unrelated_task_and_unconfigured_task_are_unchanged(fixture, tmp_path):
    helper, _, task, settings, _, _ = fixture
    env = {"PATH": "unchanged", "PYTHONPATH": "source"}
    assert helper.hydrus_test_environment(task, {}, env, tmp_path) == env
    task["instance_id"] = "different-task"
    assert helper.hydrus_test_environment(task, settings, env, tmp_path) == env
    assert not (tmp_path / "offline_vocabulary").exists()


def test_pytest_plugin_loads_document_and_preserves_failing_test(fixture, tmp_path):
    helper, _, task, settings, _, document = fixture
    original = copy.deepcopy(task)
    fake = tmp_path / "pyld"
    fake.mkdir()
    (fake / "__init__.py").write_text("")
    (fake / "jsonld.py").write_text(
        "loader = None\ndef set_document_loader(value):\n    global loader\n    loader = value\n"
    )
    (tmp_path / "test_original.py").write_text(
        "from pyld import jsonld\ndef test_document():\n"
        "    value = jsonld.loader('https://www.w3.org/ns/hydra/core')['document']\n"
        f"    assert value == {document!r}\n"
        "def test_failure_kept():\n    assert False, 'the original failure remains'\n"
    )
    for label in ("empty", "gold", "teacher"):
        env = helper.hydrus_test_environment(
            task,
            settings,
            {
                **os.environ,
                "PYTHONPATH": str(tmp_path),
                "PYTEST_ADDOPTS": "",
                "PYTEST_PLUGINS": "",
                "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
            },
            tmp_path / label,
        )
        result = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "test_original.py"],
            cwd=tmp_path,
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert result.returncode == 1, result.stdout + result.stderr
        assert "1 failed, 1 passed" in result.stdout
        receipt = json.loads((tmp_path / label / "offline_vocabulary/receipt.json").read_text())
        assert not receipt["test_nodes_or_acceptance_changed"]
    assert task == original
