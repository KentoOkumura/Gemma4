from __future__ import annotations

import ast
import copy
import hashlib
import json
import runpy
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

EXP = Path(__file__).resolve().parents[1]
SOURCE = EXP / f"{EXP.name}_rescore.py"
NB = runpy.run_path(str(SOURCE), run_name="rescore_contract_tests")
CONFIG = yaml.safe_load((EXP / "config.yaml").read_text())
CONTRACT_PATH = EXP / CONFIG["rescoring_comparison"]["parent_contract"]
CONTRACT = json.loads(CONTRACT_PATH.read_text())
COMPARE = runpy.run_path(str(EXP / "compare_rescored.py"), run_name="cpu_compare_tests")


def test_cpu_environment_matches_audited_parent_without_mutating_generation():
    before = copy.deepcopy(CONFIG)
    effective = NB["effective_rescore_config"](CONFIG)
    assert CONFIG == before
    assert "rescore" not in effective["runtime"]
    for name, value in CONTRACT["runtime_overrides"].items():
        assert effective["runtime"][name] == value
    assert effective["agent"]["evaluation"] == CONTRACT["parent_evaluation_limits"]
    assert NB["evaluation_source_sha"]() == CONTRACT["repair_source_sha256"]
    assert (
        NB["sha256_file"](CONTRACT_PATH) == CONFIG["rescoring_comparison"]["parent_contract_sha256"]
    )
    deployment = CONFIG["runtime"]["kaggle"]["rescore"]
    assert deployment["enable_gpu"] is deployment["enable_internet"] is False
    assert deployment["machine_shape"] is None
    assert deployment["model_sources"] == []
    assert "VllmServer" not in SOURCE.read_text()


def test_generation_snapshot_and_agent_files_remain_fixed():
    snapshot = EXP / CONFIG["comparison"]["generation_config_snapshot"]
    assert NB["sha256_file"](snapshot) == CONFIG["comparison"]["generation_config_sha256"]
    original = yaml.safe_load(snapshot.read_text())
    for key in ("agent", "agent_files", "model", "validation"):
        assert CONFIG[key] == original[key]
    assert NB["render_agent_files"](CONFIG) == NB["render_agent_files"](original)


def test_all_shared_verification_functions_match_executed_parent():
    text = SOURCE.read_text()
    functions = {
        node.name: ast.get_source_segment(text, node)
        for node in ast.parse(text).body
        if isinstance(node, ast.FunctionDef)
    }
    assert len(CONTRACT["shared_function_sha256"]) == 11
    for name, digest in CONTRACT["shared_function_sha256"].items():
        assert hashlib.sha256(functions[name].encode()).hexdigest() == digest


def patch_input(tmp_path, defect=None):
    config = NB["effective_rescore_config"](CONFIG)
    tasks = [SimpleNamespace(instance_id="example", repo="org/repo")]
    patch = "diff --git a/source.py b/source.py\n"
    row = {
        "instance_id": "example",
        "repo": "org/repo",
        "agent_patch": patch,
        "agent_patch_sha256": hashlib.sha256(patch.encode()).hexdigest(),
        "old_resolved": False,
        "old_outcome": "timeout",
        "original_result_sha256": "original",
    }
    payload = {
        "schema_version": 1,
        "tasks_sha256": config["validation"]["tasks_sha256"],
        "source_kernel": "kentookumura/exp002-issue-reproduction-verification-inference",
        "source_kernel_version": 4,
        "original_results_sha256": "old-results",
        "records": [row],
    }
    if defect == "patch":
        row["agent_patch"] += "changed"
    elif defect == "identity":
        row["instance_id"] = "different"
    elif defect == "repo":
        row["repo"] = "other/repo"
    elif defect == "answer":
        row["gold_patch"] = "leaked-answer"
    path = tmp_path / "saved_patches.json"
    path.write_text(json.dumps(payload))
    config["runtime"]["saved_patch_rescoring"] = {
        "input_dir": str(tmp_path),
        "input_sha256": NB["sha256_file"](path),
        "source_kernel": payload["source_kernel"],
        "source_kernel_version": 4,
        "original_results_sha256": "old-results",
    }
    if defect == "provenance":
        config["runtime"]["saved_patch_rescoring"]["source_kernel_version"] = 2
    elif defect == "input_sha":
        config["runtime"]["saved_patch_rescoring"]["input_sha256"] = "0" * 64
    return config, tasks, payload


@pytest.mark.parametrize(
    "defect", ["patch", "identity", "repo", "answer", "provenance", "input_sha"]
)
def test_rescore_rejects_changed_or_contaminated_saved_inputs(tmp_path, defect):
    config, tasks, _ = patch_input(tmp_path, defect)
    with pytest.raises(ValueError):
        NB["load_saved_patches"](config, tasks)


def test_timeout_and_empty_original_patches_are_retained(tmp_path):
    config, tasks, payload = patch_input(tmp_path)
    payload["records"][0]["agent_patch"] = ""
    payload["records"][0]["agent_patch_sha256"] = hashlib.sha256(b"").hexdigest()
    path = tmp_path / "saved_patches.json"
    path.write_text(json.dumps(payload))
    config["runtime"]["saved_patch_rescoring"]["input_sha256"] = NB["sha256_file"](path)
    assert NB["load_saved_patches"](config, tasks)["records"] == payload["records"]


def test_rescoring_summary_rejects_patch_changes_and_counts_failures():
    original = [{"instance_id": "example", "agent_patch": "", "old_resolved": False}]
    result = [
        {
            "instance_id": "example",
            "repo": "org/repo",
            "agent_patch": "",
            "state": "finished",
            "resolved": False,
            "outcome": "empty_patch",
        }
    ]
    audit = {"discriminating_ids": ["example"]}
    summary = NB["rescoring_summary"](original, result, audit, 1)
    assert summary["denominator"] == 1 and summary["resolved"] == 0
    assert summary["model_generation_run"] is False
    result[0]["agent_patch"] = "changed"
    with pytest.raises(ValueError, match="modified"):
        NB["rescoring_summary"](original, result, audit, 1)


@pytest.mark.parametrize("field", ["audit_sha256", "repair_source_sha256", "task_ids", "python"])
def test_cpu_comparison_rejects_different_audits_or_environment(field):
    common = {name: "same" for name in COMPARE["SHARED_FIELDS"]}
    common["model_generation_run"] = False
    changed = dict(common)
    changed[field] = "different"
    with pytest.raises(ValueError, match="conditions differ"):
        COMPARE["common_conditions"](common, changed)


def test_cpu_comparison_retains_unfinished_tasks_and_validates_order():
    parent = [{"instance_id": "example", "repo": "org/repo", "state": "finished", "resolved": True}]
    current = [{"instance_id": "example", "repo": "org/repo", "state": "error", "resolved": False}]
    result = COMPARE["pair_results"](["example"], parent, current)
    assert len(result) == 1 and result[0]["category"] == "incomplete"
    assert result[0]["current_resolved"] is False
    with pytest.raises(ValueError, match="order, count or identity"):
        COMPARE["pair_results"](["other"], parent, current)
