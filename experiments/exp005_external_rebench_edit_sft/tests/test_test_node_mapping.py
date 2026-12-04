"""A truncated parameter ID must never accept only one of its required cases."""

import ast
import copy
import hashlib
import importlib.util
import json
import xml.etree.ElementTree as ET
from pathlib import Path

import jupytext
import pytest
import yaml

from tests.test_support import require_saved_files

EXP = Path(__file__).resolve().parents[1]
INSTANCE = "tox-dev__sphinx-autodoc-typehints-474"
PREFIX = "tests/test_sample.py::"


@pytest.fixture
def environment():
    spec = importlib.util.spec_from_file_location(
        "node_mapping_environment", EXP / "environment.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def contract(environment):
    task = {
        "instance_id": "fixed-task",
        "base_commit": "fixed-commit",
        "test_patch": "immutable test patch",
        "install_config": {"test_cmd": "pytest tests"},
        "FAIL_TO_PASS": [PREFIX + "test_bug"],
        "PASS_TO_PASS": [PREFIX + "test_parameter[int", PREFIX + "test_regression"],
    }
    policy = {
        "base_commit": task["base_commit"],
        "source_contract_sha256": environment.test_node_contract_sha256(task),
        "pass_to_pass": {
            PREFIX + "test_parameter[int": [
                PREFIX + "test_parameter[int str]",
                PREFIX + "test_parameter[int float]",
            ],
        },
    }
    return task, {"test_node_mappings": {task["instance_id"]: policy}}


def junit(path, cases):
    suite = ET.Element("testsuite")
    for name, outcome in cases.items():
        if outcome == "missing":
            continue
        case = ET.SubElement(
            suite,
            "testcase",
            file="tests/test_sample.py",
            classname="tests.test_sample",
            name=name,
        )
        if outcome != "passed":
            ET.SubElement(case, outcome)
    ET.ElementTree(suite).write(path)
    return path


@pytest.mark.parametrize("outcome", ["passed", "failure", "error", "skipped", "missing"])
@pytest.mark.parametrize("baseline", [False, True])
def test_all_fixed_names_are_required(environment, contract, tmp_path, outcome, baseline):
    task, settings = contract
    path = junit(
        tmp_path / "report.xml",
        {
            "test_bug": "failure" if baseline else "passed",
            "test_regression": "passed",
            "test_parameter[int str]": "passed",
            "test_parameter[int float]": outcome,
            # A different case sharing the prefix cannot substitute for the missing one.
            "test_parameter[int unrelated]": "passed",
        },
    )
    result = environment.verify_junit_report(task, settings, path, int(baseline))
    assert result["resolved"] is (outcome == "passed" and not baseline)
    assert result["fail_to_pass_all_failed"] is (outcome == "passed" and baseline)
    assert result["tests"][PREFIX + "test_parameter[int float]"] == outcome
    assert len(result["tests"]) == 4
    assert "test_node_mapping" in result


def test_full_command_failure_still_rejects_all_required_passes(environment, contract, tmp_path):
    task, settings = contract
    path = junit(
        tmp_path / "report.xml",
        dict.fromkeys(
            [
                "test_bug",
                "test_regression",
                "test_parameter[int str]",
                "test_parameter[int float]",
            ],
            "passed",
        ),
    )
    assert not environment.verify_junit_report(task, settings, path, 1)["resolved"]
    assert not environment.verify_junit_report(task, settings, tmp_path / "absent.xml", 0)[
        "resolved"
    ]
    # The old exact-only behavior is retained without an explicit mapping.
    original = environment.verify_junit_report(task, {}, path, 0)
    assert not original["resolved"]
    assert original["tests"][PREFIX + "test_parameter[int"] == "missing"
    assert "test_node_mapping" not in original


@pytest.mark.parametrize(
    "field",
    [
        "base_commit",
        "test_patch",
        "test_cmd",
        "FAIL_TO_PASS",
        "PASS_TO_PASS",
    ],
)
def test_mapping_is_bound_to_immutable_grading_contract(environment, contract, field):
    task, settings = contract
    if field == "test_cmd":
        task["install_config"][field] += " changed"
    elif isinstance(task[field], list):
        task[field] = [*task[field], PREFIX + "test_changed"]
    else:
        task[field] += " changed"
    with pytest.raises(ValueError, match="test_node_mapping_contract_mismatch"):
        environment.test_nodes(task, settings)


def test_other_task_and_json_encoded_nodes(environment, contract):
    task, settings = contract
    expected = environment.test_nodes(task, settings)
    for name in ("FAIL_TO_PASS", "PASS_TO_PASS"):
        task[name] = json.dumps(task[name])
    assert environment.test_nodes(task, settings) == expected
    task["instance_id"] = "another-task"
    assert environment.test_nodes(task, settings) == (
        json.loads(task["FAIL_TO_PASS"]),
        json.loads(task["PASS_TO_PASS"]),
    )


@pytest.mark.parametrize(
    "names",
    [
        [],
        [""],
        [" "],
        [None],
        "not-a-list",
        [PREFIX + "test_parameter[int"],
        [PREFIX + "test_other[int str]"],
        [PREFIX + "test_parameter[int str]"] * 2,
    ],
)
def test_invalid_fixed_expansion_is_rejected(environment, contract, names):
    task, settings = contract
    settings["test_node_mappings"][task["instance_id"]]["pass_to_pass"][
        PREFIX + "test_parameter[int"
    ] = names
    with pytest.raises(ValueError, match="test_node_mapping_"):
        environment.test_nodes(task, settings)


def test_mapping_cannot_rewrite_required_failure(environment, contract):
    task, settings = contract
    aliases = settings["test_node_mappings"][task["instance_id"]]["pass_to_pass"]
    aliases[PREFIX + "test_bug"] = [PREFIX + "test_bug different"]
    with pytest.raises(ValueError, match="must_preserve_fail_to_pass"):
        environment.test_nodes(task, settings)


def sphinx_contract(environment):
    settings = yaml.safe_load((EXP / "config.yaml").read_text())["external_data"]
    tasks = json.loads((EXP / "assets/environment_compatibility_tasks.json").read_text())
    task = next(row for row in tasks if row["instance_id"] == INSTANCE)
    policy = settings["test_node_mappings"][INSTANCE]
    fail, passed = environment.test_nodes(task, settings)
    assert policy["base_commit"] == "c8be42f9036fd87219fbd56d00689cd372f2465a"
    assert len(task["PASS_TO_PASS"]) == 79
    assert len(policy["pass_to_pass"]) == 10
    assert sorted(map(len, policy["pass_to_pass"].values())) == [1] * 8 + [2, 3]
    assert len(fail) == 1 and len(passed) == len(set(passed)) == 82
    # Every original exact name is retained; every explicit replacement is required.
    assert set(task["PASS_TO_PASS"]) - set(policy["pass_to_pass"]) <= set(passed)
    assert fail == task["FAIL_TO_PASS"]
    return task, settings, policy


def test_sphinx_fixed_configuration_without_saved_artifacts(environment):
    sphinx_contract(environment)


def test_saved_kaggle_results_and_each_missing_mapped_case(environment, tmp_path):
    task, settings, policy = sphinx_contract(environment)
    root = EXP / "artifacts/kaggle_outputs/env_compat_verify-v1/artifacts/environment_verification"
    reports = {phase: root / INSTANCE / phase / "junit.xml" for phase in ("empty", "gold")}
    require_saved_files(root / "input_manifest.json", *reports.values())
    manifest_path = root / "input_manifest.json"
    assert (
        hashlib.sha256(manifest_path.read_bytes()).hexdigest()
        == policy["evidence"]["manifest_sha256"]
    )
    manifest = json.loads(manifest_path.read_text())
    for phase, report in reports.items():
        digest = hashlib.sha256(report.read_bytes()).hexdigest()
        assert digest == policy["evidence"]["junit_sha256"][phase]
        assert digest == manifest["files"][f"{INSTANCE}/{phase}/junit.xml"]
    baseline = environment.verify_junit_report(task, settings, reports["empty"], 1)
    gold = environment.verify_junit_report(task, settings, reports["gold"], 0)
    assert baseline["fail_to_pass_all_failed"] and not baseline["resolved"]
    assert gold["resolved"] and len(gold["tests"]) == 83
    assert not baseline["collection_errors"] and not gold["collection_errors"]
    assert all(state == "passed" for state in gold["tests"].values())
    # Reproduce the former mismatch independently of the new configuration.
    old = environment.verify_junit_report(task, {}, reports["gold"], 0)
    assert not old["resolved"]
    assert sum(state == "missing" for state in old["tests"].values()) == 10
    # Removing ANY member of either one-to-many mapping must fail closed.
    original = ET.parse(reports["gold"])
    for full in [name for names in policy["pass_to_pass"].values() for name in names]:
        tree = copy.deepcopy(original)
        removed = 0
        for parent in tree.iter():
            for child in list(parent):
                if child.tag == "testcase" and child.get("file") + "::" + child.get("name") == full:
                    parent.remove(child)
                    removed += 1
        assert removed == 1
        changed = tmp_path / "missing_case.xml"
        tree.write(changed)
        result = environment.verify_junit_report(task, settings, changed, 0)
        assert not result["resolved"], full
        assert result["tests"][full] == "missing"


@pytest.mark.parametrize("kind", ["data", "inference", "env_compat_verify"])
def test_notebooks_use_same_grading_helpers_and_preserve_source(kind):
    names = {"test_node_contract_sha256", "test_nodes", "verify_junit_report", "parse_junit"}

    def helpers(source):
        return {
            node.name: ast.dump(node)
            for node in ast.parse(source).body
            if isinstance(node, ast.FunctionDef) and node.name in names
        }

    path = EXP / f"{EXP.name}_{kind}.py"
    source = path.read_text()
    assert helpers(source) == helpers((EXP / "environment.py").read_text())
    klass = next(
        node
        for node in ast.parse(source).body
        if getattr(node, "name", "") == "ExternalEnvironment"
    )
    method = next(
        node for node in klass.body if getattr(node, "name", "") == "_verify_in_environment"
    )
    calls = [
        node
        for node in ast.walk(method)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "verify_junit_report"
    ]
    assert len(calls) == 1
    assert (
        ast.unparse(calls[0])
        == "verify_junit_report(self.task, self.settings, report, result.returncode)"
    )
    notebook = jupytext.read(path.with_suffix(".ipynb"))
    code = "\n\n".join(cell.source for cell in notebook.cells if cell.cell_type == "code")
    assert ast.dump(ast.parse(code)) == ast.dump(ast.parse(source))
