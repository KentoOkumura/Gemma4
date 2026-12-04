"""The three-task continuation must preserve generation and grading contracts."""

import ast
import copy
import hashlib
import json
from pathlib import Path

import yaml

EXP = Path(__file__).resolve().parents[1]
KIND = "data_hydrus"
PARENT = "data_round6_001"


def definitions(source):
    return {
        node.name: node
        for node in ast.parse(source).body
        if isinstance(node, (ast.FunctionDef, ast.ClassDef))
    }


def test_teacher_only_adds_verified_vocabulary_before_original_test_execution():
    parent_path = EXP / f"{EXP.name}_{PARENT}.py"
    source_path = EXP / f"{EXP.name}_{KIND}.py"
    parent = definitions(parent_path.read_text())
    source = definitions(source_path.read_text().replace(source_path.name, parent_path.name))
    assert set(source) == set(parent) | {"hydrus_test_environment"}
    helper = definitions((EXP / "hydrus_offline.py").read_text())["hydrus_test_environment"]
    assert ast.dump(source.pop("hydrus_test_environment")) == ast.dump(helper)
    method = next(
        n
        for n in source["ExternalEnvironment"].body
        if isinstance(n, ast.FunctionDef) and n.name == "_verify_in_environment"
    )
    inserted = [
        n
        for n in method.body
        if isinstance(n, ast.Assign)
        and isinstance(n.value, ast.Call)
        and isinstance(n.value.func, ast.Name)
        and n.value.func.id == "hydrus_test_environment"
    ]
    expected = ast.parse(
        "env = hydrus_test_environment(self.task, self.settings, env, output)"
    ).body[0]
    assert len(inserted) == 1 and ast.dump(inserted[0]) == ast.dump(expected)
    index = method.body.index(inserted[0])
    assert isinstance(method.body[index - 1], ast.Assign)
    assert method.body[index - 1].targets[0].id == "env"
    method.body.remove(inserted[0])
    assert {k: ast.dump(v) for k, v in source.items()} == {
        k: ast.dump(v) for k, v in parent.items()
    }


def test_teacher_settings_only_change_remaining_partition_and_fixed_vocabulary():
    parent = yaml.safe_load((EXP / "assets/data_round6_001_20261029.yaml").read_text())
    frozen = yaml.safe_load((EXP / "assets/data_hydrus_config_20261030.yaml").read_text())
    unchanged = copy.deepcopy(frozen)
    policy = unchanged["external_data"].pop("hydrus_offline_vocabulary")
    plan = unchanged["external_data"].pop("corpus_parallel")["plan"]
    parent["external_data"].pop("corpus_parallel")
    runtime = unchanged["runtime"]["kaggle"].pop(KIND)
    assert unchanged == parent
    assert frozen["external_data"]["test_timeout_seconds"] == 240
    assert plan["worker_count"] == 1 and plan["expected_issues"] - plan["processed_issues"] == 3
    assert plan["verification_version"] == 2
    assert set(policy["tasks"]) == {f"http-apis__hydrus-{i}" for i in (590, 591, 593)}
    assert runtime["model_sources"] == []
    assert not runtime["enable_gpu"] and not runtime["enable_internet"]
    assert runtime["dataset_sources"] == parent["runtime"]["kaggle"][PARENT]["dataset_sources"]
    original_sources = parent["runtime"]["kaggle"][PARENT]["kernel_sources"]
    assert runtime["kernel_sources"] == [
        s for s in original_sources if s != "kentookumura/exp005-corpus-round6-verify"
    ] + ["kentookumura/exp005-corpus-round7-verify"]
    diagnostic = yaml.safe_load((EXP / "assets/hydrus_diagnostic_config_20261029.yaml").read_text())
    assert policy == diagnostic["external_data"]["hydrus_offline_vocabulary"]
    root = EXP / policy["directory"]
    manifest = root / "manifest.json"
    assert hashlib.sha256(manifest.read_bytes()).hexdigest() == policy["manifest_sha256"]
    for item in json.loads(manifest.read_text())["sources"].values():
        assert hashlib.sha256((root / item["file"]).read_bytes()).hexdigest() == item["sha256"]
    assert (
        hashlib.sha256((EXP / policy["plugin"]).read_bytes()).hexdigest() == policy["plugin_sha256"]
    )
