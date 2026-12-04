"""Prove the runtime and packaged candidate change only the task time budget."""

import copy
import hashlib
import sys
import types
import zipfile

import pytest
import yaml
from test_control import CONFIG, EXP, NB


def test_candidate_zip_changes_only_time_and_matching_time_descriptions():
    files = NB["render_variant_files"](CONFIG, EXP)
    with zipfile.ZipFile(EXP / "assets/submission_v13.zip") as archive:
        previous = {name: archive.read(name).decode() for name in archive.namelist()}
    assert set(files) == set(previous)
    changed = {name for name in files if files[name] != previous[name]}
    assert changed == {"eval_config.yaml", "prompts/system.md", "skills/budget-control/SKILL.md"}
    assert files["eval_config.yaml"] == previous["eval_config.yaml"].replace(
        "max_time_minutes: 8", "max_time_minutes: 7"
    )
    for name in changed - {"eval_config.yaml"}:
        assert files[name] == previous[name].replace("8-minute", "7-minute")
    parent = yaml.safe_load((EXP / "assets/budget_7min_parent_config.yaml").read_text())
    assert CONFIG["agent"] == parent["agent"]
    assert CONFIG["control"] == parent["control"]
    assert CONFIG["model"] == parent["model"]
    assert CONFIG["validation"] == parent["validation"]
    packaging = CONFIG["runtime"]["submission_packaging"]
    assert packaging["evaluated_kernel_version"] == 15
    assert packaging["archive"] == "assets/submission_v15.zip"
    archive_path = EXP / packaging["archive"]
    assert hashlib.sha256(archive_path.read_bytes()).hexdigest() == packaging["archive_sha256"]
    with zipfile.ZipFile(archive_path) as archive:
        assert {name: archive.read(name).decode() for name in archive.namelist()} == files
    checkpoint = CONFIG["runtime"].get("resume_checkpoint")
    if checkpoint:
        assert checkpoint["kernel_version"] == 14
        assert checkpoint["preserved_finished_tasks"] == 124
        assert checkpoint["preserved_interrupted_tasks"] == 1
        assert CONFIG["runtime"]["resume_dir"] == "resume/full_generation_v8_v14"
        with zipfile.ZipFile(EXP / "assets/execution_seven_minute_v8_source.zip") as archive:
            original = yaml.safe_load(archive.read("config.yaml"))
        normalized = copy.deepcopy(CONFIG)
        normalized["runtime"]["resume_dir"] = None
        normalized["runtime"].pop("resume_checkpoint")
        infer = normalized["runtime"]["kaggle"]["inference"]
        infer["dataset_sources"].remove("kentookumura/gemma4-exp004-resume-v14/1")
        infer["bootstrap_files"].remove("assets/resume_dataset_v14_sha256.json")
        normalized["runtime"]["submission_packaging"] = original["runtime"]["submission_packaging"]
        normalized["runtime"]["kaggle"]["submission"] = original["runtime"]["kaggle"]["submission"]
        assert normalized == original
    else:
        assert CONFIG["runtime"]["resume_dir"] is None
    assert not CONFIG["runtime"]["raw_call_diagnostic"]["enabled"]
    assert CONFIG["runtime"]["output_dir"] == "artifacts/full_generation_v8"
    assert CONFIG["comparison"]["evidence_revision"] == "v8"


def test_runtime_and_archive_use_same_limits_while_control_stays_at_eight(monkeypatch, tmp_path):
    for module_name, attributes in {
        "google.adk.agents.context_cache_config": {"ContextCacheConfig": types.SimpleNamespace},
        "google.adk.apps._configs": {"EventsCompactionConfig": types.SimpleNamespace},
        "swegemma.config": {
            "EvalConfig": types.SimpleNamespace,
            "build_submission_limits": lambda: (None, None),
        },
    }.items():
        module = types.ModuleType(module_name)
        module.__dict__.update(attributes)
        monkeypatch.setitem(sys.modules, module_name, module)
    runtime = NB["make_variant_eval_config"](CONFIG, {}, {}, tmp_path, tmp_path)
    files = NB["render_variant_files"](CONFIG, EXP)
    packaged = yaml.safe_load(files["eval_config.yaml"])["evaluation"]
    assert packaged == {
        "timeout_seconds": 240,
        "max_tool_calls": 28,
        "max_time_minutes": 7,
        "max_turns": 80,
    }
    assert {key: getattr(runtime, key) for key in packaged} == packaged
    assert NB["common_contract"](CONFIG)["generation_limits"] == packaged
    control = copy.deepcopy(CONFIG)
    control["comparison"]["active_variant"] = "budget_fit"
    control_files = NB["render_variant_files"](control, EXP)
    assert yaml.safe_load(control_files["eval_config.yaml"])["evaluation"]["max_time_minutes"] == 8
    assert NB["common_contract"](control)["generation_limits"]["max_time_minutes"] == 8


def test_candidate_override_rejects_unapproved_other_limit():
    config = copy.deepcopy(CONFIG)
    config["candidate"]["evaluation"]["max_tool_calls"] = 20
    with pytest.raises(ValueError, match="only the per-task time"):
        NB["effective_evaluation"](config)
