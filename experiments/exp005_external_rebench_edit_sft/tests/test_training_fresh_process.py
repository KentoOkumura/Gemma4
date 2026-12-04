"""An installed extension must not share the Notebook's pre-install module cache."""

import ast
import hashlib
import importlib
import json
import os
import subprocess
from pathlib import Path

import pytest

EXP = Path(__file__).resolve().parents[1]


@pytest.fixture
def runtime(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(EXP))
    training = importlib.import_module("training")
    wheels = tmp_path / "wheels"
    wheels.mkdir()
    manifest = {"git_revisions": {"axolotl": "fixed"}, "files": {"example.whl": "checked"}}
    raw = json.dumps(manifest).encode()
    (wheels / "input_manifest.json").write_bytes(raw)
    config = {
        "training": {
            "wheelhouse_dir": str(wheels),
            "wheel_manifest_sha256": hashlib.sha256(raw).hexdigest(),
            "git_revisions": manifest["git_revisions"],
            "job_deadline_unix": 2000000000.0,
            "epochs": 1,
        }
    }
    (tmp_path / "config.json").write_text(json.dumps(config))
    source = tmp_path / "worker.py"
    source.write_text(
        "import json, os, sys\nfrom pathlib import Path\n"
        f"sys.path.insert(0, {str(EXP)!r})\n"
        "import training\n"
        "config = json.loads(Path('config.json').read_text())\n"
        "config['training']['job_deadline_unix'] = None\n"
        "manifest = training.load_training_process_receipt(\n"
        "    config, __file__, os.environ['EXP005_TRAINING_PROCESS_RECEIPT'])\n"
        "import exp005_test_cached_dependency\n"
        "Path('result.json').write_text(json.dumps({\n"
        "    'pid': os.getpid(), 'config': config, 'manifest': manifest,\n"
        "    'version': exp005_test_cached_dependency.VERSION}))\n"
    )
    return training, tmp_path, config, source, manifest


def test_fresh_process_reloads_updated_dependency_and_preserves_deadline(runtime, monkeypatch):
    training, root, config, source, manifest = runtime
    dependency = root / "exp005_test_cached_dependency.py"
    dependency.write_text("VERSION = 'old'\n")
    monkeypatch.syspath_prepend(str(root))
    cached = importlib.import_module("exp005_test_cached_dependency")
    assert cached.VERSION == "old"
    dependency.write_text("VERSION = 'new-pinned-version'\n")
    importlib.invalidate_caches()
    assert importlib.import_module("exp005_test_cached_dependency").VERSION == "old"
    training.launch_fresh_training(config, source, manifest)
    result = json.loads((root / "result.json").read_text())
    assert result["pid"] != os.getpid()
    assert result["version"] == "new-pinned-version"
    assert result["config"] == config
    assert result["manifest"] == manifest


def test_fresh_worker_failure_is_not_swallowed_or_retried(runtime):
    training, _, config, source, manifest = runtime
    source.write_text("raise SystemExit(7)\n")
    with pytest.raises(subprocess.CalledProcessError) as failure:
        training.launch_fresh_training(config, source, manifest)
    assert failure.value.returncode == 7


@pytest.mark.parametrize("fault", ["pid", "source", "config", "wheel", "deadline"])
def test_process_receipt_rejects_changed_inputs(runtime, monkeypatch, fault):
    training, root, config, source, manifest = runtime
    monkeypatch.setattr(training.subprocess, "run", lambda *a, **kw: None)
    training.launch_fresh_training(config, source, manifest)
    path = root / "artifacts/training_process_receipt.json"
    receipt = json.loads(path.read_text())
    if fault != "pid":
        receipt["installer_pid"] = -1
    if fault == "source":
        source.write_text("changed")
    elif fault == "config":
        config["training"]["epochs"] = 2
    elif fault == "wheel":
        (root / "wheels/input_manifest.json").write_text("changed")
    elif fault == "deadline":
        receipt["job_deadline_unix"] = None
    path.write_text(json.dumps(receipt))
    with pytest.raises(ValueError):
        training.load_training_process_receipt(config, source, path)


def test_notebook_parent_stops_after_one_child_without_using_updated_modules(runtime, monkeypatch):
    training, root, config, _, manifest = runtime
    import yaml

    config["training"].update(
        profile="test", profiles={"test": {"world_size": 4, "accumulation": 4}}, effective_batch=16
    )
    config["runtime"] = {"notebook_time_limit_hours": 12, "gpu_session_limit_seconds": 1000}
    (root / "config.yaml").write_text(yaml.safe_dump(config))
    monkeypatch.chdir(root)
    real_is_dir = Path.is_dir
    monkeypatch.setattr(Path, "is_dir", lambda p: str(p) == "/kaggle/working" or real_is_dir(p))
    monkeypatch.delenv("EXP005_TRAINING_PROCESS_RECEIPT", raising=False)
    calls = []
    tree = ast.parse((EXP / f"{EXP.name}_train.py").read_text())
    environment = {"__name__": "test_notebook"}
    exec(compile(tree, "train.py", "exec"), environment)
    environment.update(
        __name__="__main__",
        check_training_hardware=lambda profile: [{"name": "L4"}] * 4,
        install_training_wheels=lambda config: calls.append("install") or manifest,
        launch_fresh_training=lambda *args: calls.append("launch"),
        verify_training_stack=lambda config: pytest.fail("parent entered updated stack"),
    )
    blocks = ast.Module(body=[n for n in tree.body if isinstance(n, ast.If)], type_ignores=[])
    exec(compile(blocks, "train.py", "exec"), environment)
    assert calls == ["install", "launch"]
    assert environment["RUN_TRAINING"] is False
    # A stale quota-derived runtime value must not truncate the launched training job.
    assert environment["CONFIG"]["training"]["job_deadline_unix"] == environment["STARTED"] + 43200


def test_fresh_process_helpers_match_notebook():
    helpers = {
        "training_process_config_sha",
        "launch_fresh_training",
        "load_training_process_receipt",
    }
    definitions = []
    for name in ("training.py", f"{EXP.name}_train.py"):
        tree = ast.parse((EXP / name).read_text())
        definitions.append(
            {
                n.name: ast.dump(n)
                for n in tree.body
                if isinstance(n, ast.FunctionDef) and n.name in helpers
            }
        )
    assert set(definitions[0]) == helpers
    assert definitions[0] == definitions[1]
