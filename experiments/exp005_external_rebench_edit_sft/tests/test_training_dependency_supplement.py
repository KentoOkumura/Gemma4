"""Validate offline SDK compatibility before any training or fresh-process imports."""

import ast
import copy
import hashlib
import importlib
import json
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

EXP = Path(__file__).resolve().parents[1]


@pytest.fixture
def runtime(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(EXP))
    training = importlib.import_module("training")
    config = yaml.safe_load((EXP / "config.yaml").read_text())
    policy = copy.deepcopy(config["training"]["dependency_supplement"])
    policy["wheels"] = {k: v for k, v in policy["wheels"].items() if k in {"boto3", "s3transfer"}}
    policy["required_versions"] = {
        k: v
        for k, v in policy["required_versions"].items()
        if k in {"boto3", "s3transfer", "botocore"}
    }
    policy.pop("import_versions", None)
    config = {"training": {"dependency_supplement": policy}}
    for entry in policy["wheels"].values():
        target = tmp_path / entry["file"]
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(EXP / entry["file"], target)
    monkeypatch.chdir(tmp_path)
    versions = dict(policy["required_versions"], jmespath="1.1.0")
    monkeypatch.setattr(training.importlib.metadata, "version", lambda name: versions[name])
    return training, config, versions


def test_official_sdk_metadata_constraints_agree_with_fixed_botocore(runtime):
    training, config, _ = runtime
    proof = training.verify_training_dependency_supplement(config)
    assert proof["versions"] == {"boto3": "1.41.5", "s3transfer": "0.15.0", "botocore": "1.41.5"}
    before = training.verify_training_dependency_supplement(config, verify_installed=False)
    assert before["versions"] == {} and before["wheels"] == proof["wheels"]


@pytest.mark.parametrize("fault", ["sha", "metadata", "installed", "transitive", "escape"])
def test_supplement_rejects_invalid_wheel_or_runtime(runtime, fault):
    training, config, versions = runtime
    policy = config["training"]["dependency_supplement"]
    if fault == "sha":
        Path(policy["wheels"]["boto3"]["file"]).write_bytes(b"changed")
    elif fault == "metadata":
        policy["required_versions"]["boto3"] = "1.41.6"
        policy["wheels"]["boto3"]["version"] = "1.41.6"
    elif fault == "installed":
        versions["botocore"] = "1.43.36"
    elif fault == "transitive":
        versions["jmespath"] = "3.0.0"
    else:
        policy["wheels"]["boto3"]["file"] = "../outside.whl"
    with pytest.raises(ValueError, match="training_supplement"):
        training.verify_training_dependency_supplement(config)


def test_install_adds_pinned_wheels_offline_in_same_install(runtime, monkeypatch, tmp_path):
    training, config, _ = runtime
    root = tmp_path / "original"
    root.mkdir()
    manifest = {"git_revisions": {"axolotl": "fixed"}, "files": {"original.whl": "verified"}}
    (root / "input_manifest.json").write_text(json.dumps(manifest))
    config["training"].update(wheelhouse_dir=str(root), git_revisions=manifest["git_revisions"])
    monkeypatch.setattr(training, "verify_input_manifest", lambda path: manifest)
    commands = []
    monkeypatch.setattr(
        training.subprocess, "run", lambda command, **kwargs: commands.append(command)
    )
    training.install_training_wheels(config)
    assert len(commands) == 1
    assert commands[0][1:7] == [
        "-m",
        "pip",
        "install",
        "--no-index",
        "--no-deps",
        "--force-reinstall",
    ]
    assert len([name for name in commands[0] if name.endswith(".whl")]) == 3
    manifest["files"][
        Path(config["training"]["dependency_supplement"]["wheels"]["boto3"]["file"]).name
    ] = "sha"
    with pytest.raises(ValueError, match="overrides_fixed_wheel"):
        training.install_training_wheels(config)
    assert len(commands) == 1


def test_import_failure_is_not_hidden(runtime, monkeypatch):
    training, config, versions = runtime

    def import_module(name):
        if name == "boto3":
            raise ImportError("DocumentModifiedShape")
        return SimpleNamespace(__version__=versions[name])

    monkeypatch.setattr(training.importlib, "import_module", import_module)
    with pytest.raises(ImportError, match="DocumentModifiedShape"):
        training.verify_training_supplement_imports(config)


def test_process_receipt_rejects_supplement_tampering(runtime, monkeypatch, tmp_path):
    training, config, _ = runtime
    root = tmp_path / "original"
    root.mkdir()
    manifest = {"git_revisions": {"axolotl": "fixed"}, "files": {}}
    raw = json.dumps(manifest).encode()
    (root / "input_manifest.json").write_bytes(raw)
    config["training"].update(
        wheelhouse_dir=str(root),
        wheel_manifest_sha256=hashlib.sha256(raw).hexdigest(),
        git_revisions=manifest["git_revisions"],
        job_deadline_unix=2000000000.0,
    )
    source = tmp_path / "worker.py"
    source.write_text("# no training")
    monkeypatch.setattr(training.subprocess, "run", lambda *a, **kw: None)
    training.launch_fresh_training(config, source, manifest)
    path = tmp_path / "artifacts/training_process_receipt.json"
    receipt = json.loads(path.read_text())
    receipt["installer_pid"] = -1
    receipt["dependency_supplement"]["versions"]["boto3"] = "changed"
    path.write_text(json.dumps(receipt))
    with pytest.raises(ValueError, match="training_process_dependency_supplement_mismatch"):
        training.load_training_process_receipt(config, source, path)


def test_supplement_helpers_match_canonical_notebook():
    helpers = {
        "verify_training_dependency_supplement",
        "verify_training_supplement_imports",
        "install_training_wheels",
        "training_supplement_wheel_path",
        "verify_training_vision_runtime",
        "verify_training_gemma_imports",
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
