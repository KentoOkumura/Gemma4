import copy
import hashlib
import json
from types import SimpleNamespace

import pytest
from test_control import CONFIG, EXP, NB


@pytest.fixture
def diagnostic_config():
    config = copy.deepcopy(CONFIG)
    config["runtime"]["raw_call_diagnostic"]["enabled"] = True
    config["runtime"]["resume_dir"] = None
    config["runtime"].pop("resume_checkpoint", None)
    return config


def test_selected_tasks_match_saved_failure_evidence_and_keep_agent_identical(diagnostic_config):
    diagnostic = diagnostic_config["runtime"]["raw_call_diagnostic"]
    assert diagnostic["enabled"] is True
    path = EXP / diagnostic["task_selection_source"]
    assert (
        hashlib.sha256(path.read_bytes()).hexdigest() == diagnostic["task_selection_source_sha256"]
    )
    source = json.loads(path.read_text())
    ids = diagnostic["task_ids"]
    assert ids == source["task_ids"]
    assert set(ids) == {event["instance_id"] for event in source["events"]}
    assert ids == ["requests_7309", "fastapi_14349", "fastapi_13713", "requests_6589"]
    tasks = [SimpleNamespace(instance_id=name) for name in ["unrelated", *ids, "requests_7505"]]
    assert [
        task.instance_id for task in NB["select_generation_tasks"](diagnostic_config, tasks)
    ] == ids
    full = copy.deepcopy(CONFIG)
    full["runtime"]["raw_call_diagnostic"]["enabled"] = False
    assert NB["select_generation_tasks"](full, tasks) is tasks
    files = NB["render_variant_files"](CONFIG, EXP)
    # The original text-request proof is immutable; normalize the approved time-only change.
    files["eval_config.yaml"] = files["eval_config.yaml"].replace(
        "max_time_minutes: 7", "max_time_minutes: 8"
    )
    for name in ("prompts/system.md", "skills/budget-control/SKILL.md"):
        files[name] = files[name].replace("7-minute", "8-minute")
    proof = json.loads((EXP / "metrics.json").read_text())["evidence"]["text_request_revision"]
    assert {
        name: hashlib.sha256(text.encode()).hexdigest() for name, text in files.items()
    } == proof["file_sha256"]
    previous = {"development_evaluation": {"old": True}, "generation_revisions": {"v7": {}}}
    metrics = {"evidence": copy.deepcopy(previous)}
    result = NB["evaluation_proof"](metrics, diagnostic_config)
    assert result["performance_result"] is False and result["task_ids"] == ids
    for key, value in previous.items():
        assert metrics["evidence"][key] == value


@pytest.mark.parametrize("ids", [[], ["same", "same"], [None], "requests_7309", [""]])
def test_diagnostic_rejects_invalid_task_selection(ids, diagnostic_config):
    config = diagnostic_config
    config["runtime"]["raw_call_diagnostic"]["task_ids"] = ids
    with pytest.raises(ValueError, match="Diagnostic requires"):
        NB["select_generation_tasks"](config, [])


def test_diagnostic_rejects_missing_tasks_reordering_and_resumption(diagnostic_config):
    ids = diagnostic_config["runtime"]["raw_call_diagnostic"]["task_ids"]
    for names in (ids[:-1], ids[::-1], [*ids, ids[0]]):
        with pytest.raises(ValueError, match="missing or duplicated"):
            NB["select_generation_tasks"](
                diagnostic_config, [SimpleNamespace(instance_id=n) for n in names]
            )
    config = diagnostic_config
    config["runtime"]["resume_dir"] = "old-result"
    with pytest.raises(ValueError, match="fresh attempts"):
        NB["select_generation_tasks"](config, [])
