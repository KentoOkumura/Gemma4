"""Reject stale task dependencies while retaining the original grading command."""

import copy
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

EXP = Path(__file__).resolve().parents[1]


@pytest.fixture
def environment():
    spec = importlib.util.spec_from_file_location("compat_environment", EXP / "environment.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def policy():
    return {
        "install_timeout_seconds": 30,
        "dependency_compatibility": {
            "one": {"base_commit": "fixed", "requirements": ["pytest==8.4.2"]}
        },
    }


@pytest.mark.parametrize("installed", ["pytest==8.4.2\n", "pytest==9.1.1\n", ""])
def test_offline_original_commands_obey_pins_and_prove_actual_versions(
    tmp_path, environment, policy, installed, monkeypatch
):
    task = {
        "instance_id": "one",
        "base_commit": "fixed",
        "install_config": {"install": ["pip install -e .", "pip install pytest"]},
    }
    original = copy.deepcopy(task)
    monkeypatch.setenv("PIP_CONSTRAINT", "/unrelated/constraints.txt")
    monkeypatch.setenv("PIP_BUILD_CONSTRAINT", "/unrelated/build.txt")
    commands = []

    def runner(argv, **kwargs):
        env = kwargs["env"]
        assert Path(env["PIP_CONSTRAINT"]).read_text() == "pytest==8.4.2\n"
        assert env["UV_CONSTRAINT"] == env["PIP_CONSTRAINT"]
        assert "PIP_BUILD_CONSTRAINT" not in env
        assert env["PIP_NO_INDEX"] == env["UV_OFFLINE"] == "1"
        commands.append(argv)
        return subprocess.CompletedProcess(argv, 0, installed if "freeze" in argv else "310", "")

    args = (task, tmp_path / "venv", tmp_path, tmp_path / "audit", tmp_path / "wheels", policy)
    if installed == "pytest==8.4.2\n":
        result = environment.install_task_offline(*args, runner=runner)
        assert result["compatibility_constraints"] == ["pytest==8.4.2"]
    else:
        with pytest.raises(ValueError, match="version_mismatch"):
            environment.install_task_offline(*args, runner=runner)
    assert task == original
    assert [row[-1] for row in commands if row[0] == "bash"] == task["install_config"]["install"]


def test_pins_are_task_and_commit_specific(tmp_path, environment, policy):
    task = {"instance_id": "one", "base_commit": "different"}
    with pytest.raises(ValueError, match="base_commit_mismatch"):
        environment.task_dependency_constraints(task, policy)
    task["instance_id"] = "other"
    env = {"PIP_CONSTRAINT": "/unrelated"}
    assert environment.apply_dependency_constraints(task, policy, env, tmp_path) == []
    assert "PIP_CONSTRAINT" not in env and not list(tmp_path.iterdir())
    task.update(instance_id="one", base_commit="fixed")
    policy["dependency_compatibility"]["one"]["requirements"] = ["pytest<9"]
    with pytest.raises(ValueError, match="exact_versions"):
        environment.task_dependency_constraints(task, policy)


def test_older_receipt_cannot_satisfy_new_pins(tmp_path, environment, policy, monkeypatch):
    import sys
    from types import SimpleNamespace

    monkeypatch.setitem(sys.modules, "swegemma.sandbox", SimpleNamespace(SubprocessManager=None))
    task = {"instance_id": "one", "base_commit": "fixed"}
    folder = tmp_path / "input/dependency_receipts"
    folder.mkdir(parents=True)
    (folder / "one.json").write_text(
        json.dumps(
            {
                "instance_id": "one",
                "ready": True,
                "installed": "pytest==9.1.1\n",
            }
        )
    )
    with pytest.raises(ValueError, match="constraints_receipt_mismatch"):
        environment.ExternalEnvironment(task, folder.parent, tmp_path / "audit", policy)


def test_external_service_exclusion_prevents_sandbox_creation(tmp_path, environment):
    task = {"instance_id": "one", "base_commit": "fixed"}
    settings = {
        "environment_exclusions": {
            "one": {"base_commit": "fixed", "reason": "databricks_connection_required"}
        }
    }
    with pytest.raises(RuntimeError, match="external_environment_excluded: databricks"):
        environment.ExternalEnvironment(task, tmp_path, tmp_path / "audit", settings)
    assert not (tmp_path / "audit").exists()


def inventory_fixture(tmp_path):
    root = tmp_path / "inputs"
    root.mkdir()
    data = {"project": "Python", "version": "3.10", "count": 1}
    (root / "objects.inv").write_bytes(b"saved inventory")
    (root / "objects.json").write_text(json.dumps(data))
    policy = {
        "base_commit": "fixed",
        "inventory": {
            "url": "https://docs.python.org/3.10/objects.inv",
            "project": "Python",
            "cache_key": "python3.10/objects.inv",
            "raw_file": "objects.inv",
            "json_file": "objects.json",
        },
    }
    receipt = {
        "test_runtime": policy,
        "files": {
            path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in root.iterdir()
        },
    }
    task = {
        "instance_id": "one",
        "base_commit": "fixed",
        "install_config": {"test_cmd": "pytest -q -p no:cacheprovider test_cache.py test_other.py"},
    }
    settings = {"task_test_runtime": {"one": policy}}
    return root, task, settings, receipt, data


def test_saved_inventory_satisfies_real_pytest_cache_without_omitting_other_failures(
    tmp_path, environment
):
    import shlex

    root, task, settings, receipt, data = inventory_fixture(tmp_path)
    original = copy.deepcopy(task)
    (tmp_path / "test_cache.py").write_text(
        "def test_cached_inventory(pytestconfig):\n"
        "    data = pytestconfig.cache.get('python3.10/objects.inv', None)\n"
        f"    assert data == {data!r}, 'must not require an online inventory lookup'\n"
    )
    (tmp_path / "test_other.py").write_text("def test_extra():\n    assert False, 'not skipped'\n")
    for phase in ("empty", "gold"):
        output = tmp_path / phase
        output.mkdir()
        command = environment.configure_test_command(task, settings, root, receipt, output)
        argv = shlex.split(command)
        assert argv[:6] == ["pytest", "-q", "-p", "cacheprovider", "test_cache.py", "test_other.py"]
        result = subprocess.run(
            [sys.executable, "-m", *argv],
            cwd=tmp_path,
            text=True,
            capture_output=True,
            env={**os.environ, "PYTEST_ADDOPTS": "", "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1"},
        )
        assert result.returncode == 1
        assert "1 failed, 1 passed" in result.stdout
        proof = json.loads((output / "test_runtime.json").read_text())
        assert not proof["test_nodes_or_acceptance_changed"]
    assert task == original


@pytest.mark.parametrize("change", ["raw", "json", "receipt", "base"])
def test_inventory_mismatch_is_rejected_before_cache_creation(tmp_path, environment, change):
    root, task, settings, receipt, _ = inventory_fixture(tmp_path)
    if change == "raw":
        (root / "objects.inv").write_bytes(b"changed")
    elif change == "json":
        (root / "objects.json").write_text("{}")
    elif change == "receipt":
        receipt["test_runtime"] = {}
    else:
        task["base_commit"] = "other"
    with pytest.raises(ValueError, match="mismatch"):
        environment.configure_test_command(task, settings, root, receipt, tmp_path / "audit")
    assert not (tmp_path / "audit").exists()


def test_inventory_preparation_has_bounded_download_and_records_both_files(tmp_path, monkeypatch):
    import io

    monkeypatch.syspath_prepend(str(EXP))
    spec = importlib.util.spec_from_file_location(
        "compat_preparation", EXP / "prepare_external_dependencies.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    root, task, settings, _, data = inventory_fixture(tmp_path)
    settings.update(
        test_inventory_download_timeout_seconds=5,
        test_inventory_max_download_bytes=100,
        install_timeout_seconds=10,
    )
    calls = []

    def urlopen(url, timeout):
        calls.append((url, timeout))
        return io.BytesIO(b"fresh inventory")

    def run(deadline, argv, **kwargs):
        assert "Inventory(fname_zlib=sys.argv[1])" in argv[2]
        Path(argv[4]).write_text(json.dumps(data))
        return subprocess.CompletedProcess(argv, 0, "", "")

    monkeypatch.setattr(module.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(module, "dependency_run", run)
    files = module.prepare_test_inventory(task, settings, root, "python", None)
    assert files == {
        name: hashlib.sha256((root / name).read_bytes()).hexdigest()
        for name in ("objects.inv", "objects.json")
    }
    assert calls == [("https://docs.python.org/3.10/objects.inv", 5)]
    settings["test_inventory_max_download_bytes"] = 3
    with pytest.raises(ValueError, match="download_limit"):
        module.prepare_test_inventory(task, settings, root, "python", None)
