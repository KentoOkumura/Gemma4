"""Training must consume the complete version- and hash-pinned teacher corpus."""

import ast
import hashlib
import importlib
import json
from pathlib import Path

import pytest


@pytest.fixture
def binding(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    module = importlib.import_module("training")
    root = tmp_path / "mounted/artifacts/training_corpus"
    root.mkdir(parents=True)
    manifest = {
        "execution_finished": True,
        "processed_issues": 3,
        "expected_issues": 3,
        "revision": "fixed",
        "files": {},
    }
    path = root / "input_manifest.json"
    path.write_text(json.dumps(manifest))
    config = {
        "external_data": {"revision": "fixed"},
        "training": {
            "corpus_dir": "old",
            "corpus_input": {
                "input_dirs": [str(tmp_path / "absent"), str(root)],
                "manifest_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "expected_issues": 3,
            },
        },
    }
    return module, root, manifest, config


def test_resolve_exact_complete_corpus_and_original_fallback(binding):
    module, root, _, config = binding
    assert module.resolve_training_corpus(config) == root
    config["training"].pop("corpus_input")
    assert module.resolve_training_corpus(config) == Path("old")


@pytest.mark.parametrize(
    "fault", ["corrupt", "missing", "partial", "count", "revision", "ambiguous"]
)
def test_training_rejects_untrusted_or_incomplete_corpus(binding, tmp_path, fault):
    module, root, manifest, config = binding
    path = root / "input_manifest.json"
    if fault == "corrupt":
        path.write_text("changed")
    elif fault == "missing":
        path.unlink()
    elif fault == "ambiguous":
        other = tmp_path / "duplicate"
        other.mkdir()
        (other / "input_manifest.json").write_bytes(path.read_bytes())
        config["training"]["corpus_input"]["input_dirs"].append(str(other))
    else:
        if fault == "partial":
            manifest["execution_finished"] = False
        elif fault == "count":
            manifest["processed_issues"] -= 1
        else:
            manifest["revision"] = "different"
        path.write_text(json.dumps(manifest))
        config["training"]["corpus_input"]["manifest_sha256"] = hashlib.sha256(
            path.read_bytes()
        ).hexdigest()
    with pytest.raises(ValueError):
        module.resolve_training_corpus(config)


def test_changed_wheel_manifest_is_rejected_before_install(binding, monkeypatch):
    module, root, _, config = binding
    config["training"].update(wheelhouse_dir=str(root), wheel_manifest_sha256="0" * 64)
    monkeypatch.setattr(module.subprocess, "run", lambda *a, **kw: pytest.fail("pip called"))
    with pytest.raises(ValueError, match="training_wheel_manifest_mismatch"):
        module.install_training_wheels(config)


def test_train_notebook_uses_the_tested_input_guards():
    root = Path(__file__).resolve().parents[1]
    module = ast.parse((root / "training.py").read_text())
    notebook = ast.parse((root / f"{root.name}_train.py").read_text())
    helpers = {"resolve_training_corpus", "install_training_wheels"}
    definitions = lambda tree: {  # noqa: E731
        n.name: ast.dump(n, include_attributes=False)
        for n in tree.body
        if isinstance(n, ast.FunctionDef) and n.name in helpers
    }
    assert definitions(module) == definitions(notebook)
    corpus_assignments = [
        n
        for n in ast.walk(notebook)
        if isinstance(n, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == "CORPUS" for t in n.targets)
    ]
    assert len(corpus_assignments) == 1
    call = corpus_assignments[0].value
    assert isinstance(call, ast.Call) and isinstance(call.func, ast.Name)
    assert call.func.id == "resolve_training_corpus"
