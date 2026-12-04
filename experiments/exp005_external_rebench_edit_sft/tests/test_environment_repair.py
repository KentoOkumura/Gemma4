"""Regression checks for stopped data v3; no external tasks or network downloads."""

from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import shlex
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

EXPERIMENT = Path(__file__).resolve().parents[1]


def load(name, monkeypatch):
    monkeypatch.syspath_prepend(str(EXPERIMENT))
    spec = importlib.util.spec_from_file_location("repair_" + name, EXPERIMENT / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def receipt(root, ready=True, reason=None):
    path = root / "dependency_receipts/one.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"instance_id": "one", "ready": ready, "reason": reason}))


def archive(root, files):
    path = root / "snapshots/one.tar"
    path.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(path, "w") as stream:
        for name, text in files.items():
            content = text.encode()
            item = tarfile.TarInfo(name)
            item.size = len(content)
            stream.addfile(item, io.BytesIO(content))
    return path


@pytest.fixture
def environment_fixture(tmp_path, monkeypatch):
    module = load("environment", monkeypatch)
    sandboxes, stopped = {}, []

    class Manager:
        def __init__(self, **kwargs):
            self.sandboxes = sandboxes

        def start(self):
            identifier = str(len(sandboxes))
            root = tmp_path / "sandboxes" / identifier
            workspace, venv = root / "workspace", root / "venv"
            workspace.mkdir(parents=True)
            (venv / "bin").mkdir(parents=True)
            (venv / "bin/python").symlink_to(sys.executable)
            sandboxes[identifier] = {"workspace": workspace, "venv": venv}
            return identifier

        def stop(self, identifier):
            stopped.append(identifier)
            shutil.rmtree(sandboxes[identifier]["workspace"].parent)

    monkeypatch.setitem(sys.modules, "swegemma.sandbox", SimpleNamespace(SubprocessManager=Manager))
    task = {
        "instance_id": "one",
        "base_commit": "fixed",
        "install_config": {
            "install": [],
            "test_cmd": f"{sys.executable} -m pytest -q test_native.py",
        },
        "FAIL_TO_PASS": ["test_native.py::test_value"],
        "PASS_TO_PASS": [],
        "test_patch": "",
    }
    settings = {"install_timeout_seconds": 30, "test_timeout_seconds": 30}
    source = tmp_path / "inputs"
    receipt(source)
    return module, task, settings, source, sandboxes, stopped


def test_preparation_failure_retains_original_reason_before_starting_sandbox(
    environment_fixture, tmp_path
):
    module, task, settings, source, sandboxes, stopped = environment_fixture
    receipt(source, ready=False, reason="wheel collection failed: torch==2.2.2+cpu")
    with pytest.raises(RuntimeError, match="preparation_failed: wheel collection failed"):
        module.ExternalEnvironment(task, source, tmp_path / "audit", settings)
    assert not sandboxes and not stopped
    saved = json.loads((tmp_path / "audit/dependency_receipt.json").read_text())
    assert saved["reason"].endswith("torch==2.2.2+cpu")


def test_latest_failed_receipt_cannot_fall_back_to_older_success(environment_fixture, tmp_path):
    module, task, settings, source, sandboxes, _ = environment_fixture
    latest = tmp_path / "latest"
    receipt(latest, ready=False, reason="new failure")
    settings["dependency_dirs"] = [str(latest)]
    with pytest.raises(RuntimeError, match="new failure"):
        module.ExternalEnvironment(task, source, tmp_path / "audit", settings)
    assert not sandboxes


def test_constructor_failure_cleans_its_sandbox(environment_fixture, tmp_path):
    module, task, settings, source, sandboxes, stopped = environment_fixture
    with pytest.raises(FileNotFoundError):
        module.ExternalEnvironment(task, source, tmp_path / "audit", settings)
    assert stopped == ["0"] and not sandboxes["0"]["workspace"].exists()


def patch(before, after):
    return (
        "diff --git a/value.txt b/value.txt\n--- a/value.txt\n+++ b/value.txt\n"
        f"@@ -1 +1 @@\n-{before}\n+{after}\n"
    )


def test_grading_rebuilds_native_code_from_each_patch_without_changing_agent(
    environment_fixture, tmp_path, monkeypatch
):
    compiler = shutil.which("cc")
    if compiler is None:
        pytest.skip("Tiny native-library regression needs a C compiler")
    module, task, settings, source, sandboxes, stopped = environment_fixture
    archive(source, {"value.txt": "1\n"})
    task["test_patch"] = (
        "diff --git a/test_native.py b/test_native.py\nnew file mode 100644\n"
        "--- /dev/null\n+++ b/test_native.py\n@@ -0,0 +1,4 @@\n"
        "+import ctypes\n+from pathlib import Path\n+def test_value():\n"
        "+    assert ctypes.CDLL(str(Path('answer.so').resolve())).answer() == 2\n"
    )
    installs = []

    def install(self):
        installs.append((self.sandbox_id, self.venv))
        number = int((self.workspace / "value.txt").read_text())
        subprocess.run(
            [compiler, "-shared", "-fPIC", "-x", "c", "-", "-o", str(self.workspace / "answer.so")],
            input=f"int answer(void) {{ return {number}; }}",
            text=True,
            check=True,
            capture_output=True,
        )

    monkeypatch.setattr(module.ExternalEnvironment, "install", install)
    agent = module.ExternalEnvironment(task, source, tmp_path / "audit", settings)
    agent.install()
    original = (agent.workspace / "answer.so").read_bytes()
    empty = agent.verify("", "empty")
    gold = agent.verify(patch(1, 2), "gold")
    again = agent.verify("", "empty_again")
    assert empty["fail_to_pass_all_failed"] and not empty["resolved"]
    assert gold["resolved"] and not gold["fail_to_pass_all_failed"]
    assert again["fail_to_pass_all_failed"]
    assert (agent.workspace / "value.txt").read_text() == "1\n"
    assert (agent.workspace / "answer.so").read_bytes() == original
    assert not (agent.workspace / "test_native.py").exists()
    assert len({venv for _, venv in installs}) == 4
    assert stopped == ["1", "2", "3"]
    assert json.loads((tmp_path / "audit/gold/verification.json").read_text())["resolved"]
    agent.close()
    assert all(not row["workspace"].exists() for row in sandboxes.values())


def test_collection_error_remains_rejected_even_when_gold_passes(
    environment_fixture, tmp_path, monkeypatch
):
    module, task, settings, source, _, _ = environment_fixture
    archive(
        source,
        {
            "value.txt": "1\n",
            "test_native.py": "from built import added\ndef test_value():\n    assert added == 2\n",
        },
    )

    def install(self):
        number = int((self.workspace / "value.txt").read_text())
        (self.workspace / "built.py").write_text("added = 2\n" if number == 2 else "old = 1\n")

    monkeypatch.setattr(module.ExternalEnvironment, "install", install)
    agent = module.ExternalEnvironment(task, source, tmp_path / "audit", settings)
    try:
        empty, gold = agent.verify("", "empty"), agent.verify(patch(1, 2), "gold")
        assert empty["collection_errors"]
        assert not empty["fail_to_pass_all_failed"] and not empty["resolved"]
        assert gold["resolved"]
    finally:
        agent.close()


def test_failed_grading_install_cleans_only_grading_sandbox(
    environment_fixture, tmp_path, monkeypatch
):
    module, task, settings, source, _, stopped = environment_fixture
    archive(source, {"value.txt": "1\n"})
    agent = module.ExternalEnvironment(task, source, tmp_path / "audit", settings)

    def fail(self):
        raise RuntimeError("build failed")

    monkeypatch.setattr(module.ExternalEnvironment, "install", fail)
    with pytest.raises(RuntimeError, match="build failed"):
        agent.verify("", "empty")
    assert stopped == ["1"] and agent.workspace.exists()
    agent.close()


@pytest.mark.parametrize("failure", ["bootstrap", "timeout", None])
def test_offline_install_logs_failures_and_disables_indexes_and_caches(
    tmp_path, monkeypatch, failure
):
    module = load("environment", monkeypatch)
    task = {"instance_id": "one", "install_config": {"install": ["pip install -e ."]}}
    calls = []

    def runner(argv, **kwargs):
        calls.append((argv, kwargs))
        if "--python" in argv and failure == "bootstrap":
            return subprocess.CompletedProcess(argv, 1, "", "missing saved pip wheel")
        if argv[0] == "bash" and failure == "timeout":
            raise subprocess.TimeoutExpired(argv, 30, output=b"building", stderr=b"slow")
        return subprocess.CompletedProcess(argv, 0, "313" if "-c" in argv else "", "")

    args = (
        task,
        tmp_path / "venv",
        tmp_path,
        tmp_path / "audit",
        tmp_path / "wheels",
        {"install_timeout_seconds": 30},
    )
    if failure:
        with pytest.raises((RuntimeError, subprocess.TimeoutExpired)):
            module.install_task_offline(*args, runner=runner)
    else:
        module.install_task_offline(*args, runner=runner)
        assert any(argv == ["bash", "-c", "pip install -e ."] for argv, _ in calls)
    logs = json.loads((tmp_path / "audit/installation.json").read_text())
    assert all(row["elapsed_seconds"] >= 0 for row in logs)
    if failure == "bootstrap":
        assert logs[-1]["stderr"] == "missing saved pip wheel"
        assert not any(argv[0] == "bash" for argv, _ in calls)
    elif failure == "timeout":
        assert logs[-1]["stdout"] == "building" and logs[-1]["error"] == "timeout"
    for _, kwargs in calls:
        assert kwargs["env"]["PIP_NO_INDEX"] == "1"
        assert kwargs["env"]["UV_OFFLINE"] == "1"
        assert kwargs["env"]["PIP_NO_CACHE_DIR"] == kwargs["env"]["UV_NO_CACHE"] == "1"
        assert 0 < kwargs["timeout"] <= 30


def test_build_dependencies_include_isolated_overlay_and_dynamic_hook_packages(
    tmp_path, monkeypatch
):
    module = load("prepare_external_dependencies", monkeypatch)
    for prefix, name, version in (
        ("pip-build-env-one/overlay", "hatchling", "1.24.0"),
        ("pip-build-env-one/normal", "hatch-vcs", "0.4.0"),
        ("pip-build-env-two/overlay", "hatchling", "1.25.0"),
        ("pip-build-env-three/overlay", "poetry-core", "1.9.0"),
        ("source", "the-project", "1.0"),
    ):
        path = tmp_path / prefix / "lib/python3.11/site-packages" / f"{name}.dist-info/METADATA"
        path.parent.mkdir(parents=True)
        path.write_text(f"Name: {name}\nVersion: {version}\n")
    assert module.retained_build_requirements(tmp_path) == [
        "hatch-vcs==0.4.0",
        "hatchling==1.24.0",
        "hatchling==1.25.0",
        "poetry-core==1.9.0",
    ]


@pytest.mark.parametrize("offline_failure", [False, True])
@pytest.mark.parametrize("compatibility", [False, True])
def test_preparation_is_ready_only_after_fresh_offline_replay(
    tmp_path, monkeypatch, offline_failure, compatibility
):
    module = load("prepare_external_dependencies", monkeypatch)
    inputs = tmp_path / "inputs"
    binary = inputs / "interpreters/3.11/bin/python3"
    binary.parent.mkdir(parents=True)
    binary.touch()
    snapshot = archive(inputs, {"source.py": "original\n"})
    task = {
        "instance_id": "one",
        "base_commit": "fixed",
        "install_config": {
            "base_image_name": "python_base_311",
            "test_cmd": "pytest",
            "install": ["pip install -e ."],
        },
    }
    settings = {"external_data": {"install_timeout_seconds": 30}}
    if compatibility:
        settings["external_data"]["dependency_compatibility"] = {
            "one": {"base_commit": "fixed", "requirements": ["dependency==1.0"]}
        }
    monkeypatch.setattr(module, "ensure_task_snapshot", lambda *args: snapshot)
    wheel_calls = []

    def run(deadline, argv, **kwargs):
        if compatibility and (argv[0] == "bash" or "wheel" in argv):
            assert Path(kwargs["env"]["PIP_CONSTRAINT"]).read_text() == "dependency==1.0\n"
        if argv[0] == "bash":
            env = kwargs["env"]
            assert env["PIP_NO_CLEAN"] == "1"
            metadata = (
                Path(env["TMPDIR"]) / "pip-build-env-one/overlay/hatchling.dist-info/METADATA"
            )
            metadata.parent.mkdir(parents=True)
            metadata.write_text("Name: hatchling\nVersion: 1.24.0\n")
            (kwargs["cwd"] / "online_build_only").touch()
        if "wheel" in argv:
            wheel_calls.append(argv)
            directory = Path(argv[argv.index("--wheel-dir") + 1])
            (directory / ("backend.whl" if "--no-deps" in argv else "runtime.whl")).touch()
        text = "dependency==1.0\n" if "freeze" in argv else "Python 3.11.0"
        return subprocess.CompletedProcess(argv, 0, text, "")

    def offline(row, venv, workspace, output, wheels, config, runner):
        assert config == settings["external_data"]
        assert venv.name == "offline-venv" and workspace.name == "offline-source"
        assert (workspace / "source.py").read_text() == "original\n"
        assert not (workspace / "online_build_only").exists()
        assert (wheels / "backend.whl").exists()
        if offline_failure:
            raise RuntimeError("missing dynamic build dependency")
        output.mkdir(parents=True)
        (output / "installation.json").write_text("[]")
        return {"installed": "dependency==1.0\n"}

    monkeypatch.setattr(module, "dependency_run", run)
    monkeypatch.setattr(module, "install_task_offline", offline)
    args = (task, settings, inputs, inputs, [inputs], tmp_path / "downloads", {}, None)
    if offline_failure:
        with pytest.raises(RuntimeError, match="missing dynamic"):
            module.prepare_one(*args)
    else:
        result = module.prepare_one(*args)
        assert result["ready"] and result["offline_install_verified"]
        assert result["compatibility_constraints"] == (["dependency==1.0"] if compatibility else [])
        assert result["build_requirements"] == ["hatchling==1.24.0"]
        assert "dependency_installation/one/installation.json" in result["files"]
    assert any(argv[-1] == "hatchling==1.24.0" for argv in wheel_calls)


def test_resume_preserves_rejected_issue_without_repeating_install(tmp_path, monkeypatch):
    module = load("data_pipeline", monkeypatch)
    audit = {
        "instance_id": "one",
        "environment_verified": False,
        "reason": "missing build dependency",
    }
    contract = {"source": "same", "input": "same"}
    module.seal_issue(tmp_path, contract, audit, [])
    assert module.resume_issue(tmp_path, contract) == (audit, [])
    with pytest.raises(ValueError, match="contract_mismatch"):
        module.resume_issue(tmp_path, dict(contract, source="repaired"))


def test_changed_installer_cannot_stamp_old_saved_contract_or_create_output(tmp_path, monkeypatch):
    module = load("prepare_external_dependencies", monkeypatch)
    config = yaml.safe_load((EXPERIMENT / "config.yaml").read_text())
    expected = hashlib.sha256(
        b"\n".join(
            (EXPERIMENT / name).read_bytes()
            for name in ("prepare_external_dependencies.py", "environment.py")
        )
    ).hexdigest()
    assert config["external_data"]["dependency_preparation_next_source_sha256"] == expected
    assert expected != config["external_data"]["dependency_preparation_source_sha256"]
    with pytest.raises(ValueError, match="dependency_repair_requires_new_contract"):
        module.materialize(config, tmp_path / "must-not-be-created")
    assert not (tmp_path / "must-not-be-created").exists()


def test_timeout_kills_shell_child_and_retains_partial_output(tmp_path, monkeypatch):
    module = load("environment", monkeypatch)
    child = tmp_path / "child.py"
    pidfile = tmp_path / "pid"
    child.write_text(
        "import os, pathlib, time\n"
        f"pathlib.Path({str(pidfile)!r}).write_text(str(os.getpid()))\n"
        "print('started', flush=True)\ntime.sleep(30)\n"
    )
    command = f"{shlex.quote(sys.executable)} {shlex.quote(str(child))} & wait"
    with pytest.raises(subprocess.TimeoutExpired) as caught:
        module.run_task_command(["bash", "-c", command], timeout=1, capture_output=True, text=True)
    assert caught.value.stdout == "started\n"
    status = Path("/proc") / pidfile.read_text() / "status"
    assert not status.exists() or "\nState:\tZ" in status.read_text()
