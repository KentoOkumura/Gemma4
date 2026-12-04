"""Paired evaluation rejects a wrong adapter, missing tasks, or changed bytes."""

import ast
import hashlib
import importlib
import json
from pathlib import Path

import pytest
import yaml

EXP = Path(__file__).resolve().parents[1]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value))
    return digest(path)


@pytest.fixture(params=["module", "notebook"])
def comparison(request, monkeypatch):
    monkeypatch.syspath_prepend(str(EXP))
    name = "comparison_inputs" if request.param == "module" else EXP.name + "_inference"
    return importlib.import_module(name)


@pytest.fixture
def bundle(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(EXP))
    inputs = importlib.import_module("dependency_inputs")
    adapter, corpus = tmp_path / "adapter", tmp_path / "corpus"
    adapter_files = {
        name: write(adapter / name, {"value": name})
        for name in ("adapter_config.json", "adapter_model.safetensors")
    }
    adapter_manifest = dict(
        epoch_complete=True,
        reload_verified=True,
        training=dict(optimizer_steps=128, epoch=1.0),
        contract_sha256="selected_contract",
        files=adapter_files,
    )
    rows = [
        dict(instance_id="one", repo="confirm_repo", split="confirm"),
        dict(instance_id="two", repo="train_repo", split="train"),
    ]
    corpus_manifest = dict(
        execution_finished=True,
        processed_issues=5219,
        expected_issues=5219,
        revision="fixed",
        files={"eligible_tasks.json": write(corpus / "eligible_tasks.json", rows)},
    )
    config = dict(
        external_data=dict(revision="fixed"),
        comparison={
            "adapter_input": dict(
                kernel="owner/train",
                version=11,
                input_dirs=[str(tmp_path / "missing"), str(adapter)],
                optimizer_steps=128,
                contract_sha256="selected_contract",
                manifest_sha256=write(adapter / "adapter_manifest.json", adapter_manifest),
            ),
            "corpus_input": dict(
                kernel="owner/corpus",
                version=1,
                input_dirs=[str(corpus)],
                expected_issues=5219,
                manifest_sha256=write(corpus / "input_manifest.json", corpus_manifest),
            ),
            "expected_confirmation_tasks": 1,
        },
    )
    return config, inputs.InputVerification(config), adapter, corpus


def test_resolves_alternate_mount_and_uses_complete_selected_adapter(comparison, bundle):
    config, verification, adapter, corpus = bundle
    result = comparison.resolve_comparison_inputs(config, verification)
    assert result[:2] == (adapter, corpus)
    assert [row["instance_id"] for row in result[3]] == ["one"]


@pytest.mark.parametrize("target", ["adapter_model.safetensors", "eligible_tasks.json"])
def test_changed_consumed_bytes_are_rejected(comparison, bundle, target):
    config, verification, adapter, corpus = bundle
    path = (corpus if target == "eligible_tasks.json" else adapter) / target
    path.write_text("changed")
    with pytest.raises(ValueError, match="hash mismatch"):
        comparison.resolve_comparison_inputs(config, verification)


def test_wrong_version_manifest_and_incomplete_adapter_rejected(comparison, bundle):
    config, verification, adapter, _ = bundle
    path = adapter / "adapter_manifest.json"
    manifest = json.loads(path.read_text())
    manifest["training"]["optimizer_steps"] = 95
    write(path, manifest)
    with pytest.raises(ValueError, match="manifest_missing"):
        comparison.resolve_comparison_inputs(config, verification)
    config["comparison"]["adapter_input"]["manifest_sha256"] = digest(path)
    with pytest.raises(ValueError, match="adapter_incomplete"):
        comparison.resolve_comparison_inputs(config, verification)


def test_task_denominator_cannot_shrink(comparison, bundle):
    config, verification, _, _ = bundle
    config["comparison"]["expected_confirmation_tasks"] = 2
    with pytest.raises(ValueError, match="denominator_changed"):
        comparison.resolve_comparison_inputs(config, verification)


def test_notebook_embeds_current_verified_task_input_logic():
    notebook = ast.parse((EXP / (EXP.name + "_inference.py")).read_text())
    definitions = {
        n.name: ast.dump(n, include_attributes=False)
        for n in notebook.body
        if isinstance(n, (ast.FunctionDef, ast.ClassDef))
    }
    for module, names in {
        "task_dependency_inputs.py": ["TaskDependencyInputs", "task_input_name"],
        "dependency_inputs.py": [
            "InputVerification",
            "dependency_part_root",
            "external_input_view",
        ],
        "comparison_inputs.py": [
            "pinned_comparison_input",
            "resolve_comparison_inputs",
            "comparison_model_files",
        ],
    }.items():
        for node in ast.parse((EXP / module).read_text()).body:
            if getattr(node, "name", None) in names:
                assert definitions[node.name] == ast.dump(node, include_attributes=False)
    config = yaml.safe_load((EXP / "config.yaml").read_text())
    assert config["comparison"]["adapter_input"]["version"] == 13
    assert config["comparison"]["adapter_input"]["manifest_sha256"] == (
        "4dd65e21c623ce3f94d44f2d8d300a5d43fce42a7ed2d640bf14f45ad51e14f5"
    )
    assert not config["comparison"].get("resume_input")
    assert config["runtime"]["resume_dir"] is None
    assert config["comparison"]["corpus_input"] == config["training"]["corpus_input"]
    sources = config["runtime"]["kaggle"]["inference"]["kernel_sources"]
    assert config["comparison"]["corpus_input"]["kernel"] in sources
    assert "kentookumura/exp005-comparison-saved-v1" not in sources
    assert config["comparison"]["expected_confirmation_tasks"] == 38
    assert config["comparison"]["variants"] == ["base", "adapter"]
