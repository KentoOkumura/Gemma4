from __future__ import annotations

import ast
import copy
import hashlib
import json
import runpy
import sys
import types
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

EXP = Path(__file__).resolve().parents[1]
ROOT = EXP.parents[1]
CONFIG = yaml.safe_load((EXP / "config.yaml").read_text())
NB = runpy.run_path(str(EXP / f"{EXP.name}_inference.py"), run_name="v19_test")
CPU = runpy.run_path(str(EXP / f"{EXP.name}_rescore.py"), run_name="v19_rescore_test")
PREP = runpy.run_path(str(EXP / "prepare_comparison_inputs.py"), run_name="v19_prepare_test")


def test_archived_zip_and_all_eleven_members_are_exact(tmp_path):
    import base64

    reference = ROOT / CONFIG["reference"]["notebook"]
    assert NB["sha256_file"](reference) == CONFIG["reference"]["notebook_sha256"]
    assert (
        NB["sha256_file"](reference.with_name("kernel-metadata.json"))
        == CONFIG["reference"]["metadata_sha256"]
    )
    constants = {}
    for cell in json.loads(reference.read_text())["cells"]:
        if cell["cell_type"] == "code":
            for node in ast.parse("".join(cell["source"])).body:
                if isinstance(node, ast.Assign):
                    for target in node.targets:
                        if isinstance(target, ast.Name) and target.id in {
                            "PAYLOAD",
                            "EXPECTED_FILES",
                            "EXPECTED_ZIP_SHA256",
                        }:
                            constants[target.id] = ast.literal_eval(node.value)
    agent, path = NB["package_agent"](CONFIG, tmp_path, EXP)
    assert path.read_bytes() == base64.b64decode(constants["PAYLOAD"], validate=True)
    assert NB["sha256_file"](path) == constants["EXPECTED_ZIP_SHA256"]
    assert CONFIG["reference"]["file_sha256"] == constants["EXPECTED_FILES"]
    with zipfile.ZipFile(path) as archive:
        assert len(archive.namelist()) == 11
        for name in archive.namelist():
            assert archive.read(name) == (agent / name).read_bytes()
    # There are no hidden task IDs, parent predictions, or evaluation code in this package.
    assert set(p.relative_to(agent).as_posix() for p in agent.rglob("*") if p.is_file()) == set(
        constants["EXPECTED_FILES"]
    )


@pytest.mark.parametrize(
    "section,key,value",
    [
        ("sampling", "temperature", 0.2),
        ("sampling", "top_k", 0),
        ("analyzer_sampling", "max_output_tokens", 4096),
        ("evaluation", "timeout_seconds", 240),
        ("evaluation", "max_tool_calls", 28),
        ("analysis", "output_key", "different"),
    ],
)
def test_reference_settings_cannot_be_silently_changed(section, key, value):
    config = copy.deepcopy(CONFIG)
    config["agent"][section][key] = value
    with pytest.raises(ValueError, match="contract change"):
        NB["render_agent_files"](config, EXP)


def test_reference_archive_corruption_is_rejected(tmp_path):
    (tmp_path / "assets").mkdir()
    (tmp_path / CONFIG["reference"]["archive"]).write_bytes(b"not the original zip")
    with pytest.raises(ValueError, match="ZIP changed"):
        NB["render_agent_files"](CONFIG, tmp_path)


def compiled_tree():
    class Sampling:
        def __init__(self, value):
            self.value = value

        def model_dump(self, **kwargs):
            return self.value

    class SequentialAgent(SimpleNamespace):
        pass

    class SkillToolset:
        pass

    analyzer = SimpleNamespace(
        name="code_analyzer",
        output_key="analysis_plan",
        generate_content_config=Sampling(CONFIG["agent"]["analyzer_sampling"]),
        tools=[SimpleNamespace(name=name) for name in CONFIG["agent"]["analysis"]["tools"]],
        sub_agents=[],
    )
    stage = SequentialAgent(name="analysis_stage", sub_agents=[analyzer])
    return SimpleNamespace(
        name="swe_coder",
        generate_content_config=Sampling(CONFIG["agent"]["sampling"]),
        tools=[SimpleNamespace(name=name) for name in CONFIG["agent"]["tools"]] + [SkillToolset()],
        sub_agents=[stage],
    )


def test_compile_requires_shared_session_analyzer_and_reference_sampling():
    root = compiled_tree()
    proof = NB["compiled_agent_evidence"](root, CONFIG)
    assert proof["sub_agents"][0]["sub_agents"][0]["output_key"] == "analysis_plan"
    root.sub_agents = []
    with pytest.raises(ValueError, match="graph"):
        NB["compiled_agent_evidence"](root, CONFIG)
    root = compiled_tree()
    root.sub_agents[0].sub_agents[0].output_key = None
    with pytest.raises(ValueError, match="analysis_plan"):
        NB["compiled_agent_evidence"](root, CONFIG)


def test_cpu_and_gpu_verification_source_are_identical_to_fixed_parent():
    assert NB["evaluation_source_sha"]() == CPU["evaluation_source_sha"]()
    new_source = (EXP / f"{EXP.name}_inference.py").read_text()
    expected = json.loads((EXP / "assets/parent_function_ast_sha256.json").read_text())
    actual = {
        node.name: hashlib.sha256(ast.dump(node, include_attributes=False).encode()).hexdigest()
        for node in ast.parse(new_source).body
        if isinstance(node, ast.FunctionDef)
    }
    for name in (
        "make_eval_config",
        "make_recording_evaluator",
        "check_environment_one",
        "prepare_test_environment",
        "install_offline_wheels",
        "merge_pydantic_junit",
        "conditional_skip_validation",
    ):
        assert actual[name] == expected[name]
    assert CONFIG["runtime"]["kaggle"]["rescore"]["enable_gpu"] is False
    assert CONFIG["runtime"]["kaggle"]["rescore"]["model_sources"] == []
    assert (
        CONFIG["comparison"]["timeout_seconds"]
        == CONFIG["agent"]["evaluation"]["timeout_seconds"]
        == 300
    )
    assert "audit_dir" not in CONFIG["runtime"]["evaluation_environment"]


def test_missing_and_ambiguous_mounts_are_rejected(tmp_path):
    resolve = NB["resolve_input_directory"]
    configured = tmp_path / "datasets/owner/model"
    with pytest.raises(ValueError, match="Missing or ambiguous"):
        resolve(configured, "marker.json", tmp_path)
    actual = tmp_path / "different_mount"
    actual.mkdir()
    (actual / "marker.json").write_text("{}")
    assert resolve(configured, "marker.json", tmp_path) == actual
    second = tmp_path / "second"
    second.mkdir()
    (second / "marker.json").write_text("{}")
    with pytest.raises(ValueError, match="ambiguous"):
        resolve(configured, "marker.json", tmp_path)


def test_trace_prompt_alone_is_not_execution_proof(tmp_path):
    trace = tmp_path / "traces"
    trace.mkdir()
    (trace / "trace_fake.json").write_text(
        json.dumps(
            {
                "steps": [
                    {
                        "source": "system",
                        "message": "code_analyzer analysis_plan LOCATION: ROOT CAUSE: FIX PLAN:",
                        "extra": {"author": "code_analyzer"},
                    }
                ]
            }
        )
    )
    proof = NB["inspect_v19_trace"](tmp_path)
    assert proof["analyzer_steps"] == 0 and not proof["analysis_plan_text_observed"]
    assert not proof["state_key_value_verified"]


def test_state_capture_observes_and_restores_on_runner_error(monkeypatch, tmp_path):
    class SessionTrace:
        def record_event(self, event):
            return "original result"

    original = SessionTrace.record_event
    module = types.ModuleType("adk_eval_core.tracing")
    module.SessionTrace = SessionTrace
    monkeypatch.setitem(sys.modules, "adk_eval_core.tracing", module)

    def runner(*args):
        event = SimpleNamespace(
            author="code_analyzer",
            invocation_id="same-invocation",
            actions=SimpleNamespace(state_delta={"analysis_plan": "LOCATION: file.py"}),
        )
        assert SessionTrace().record_event(event) == "original result"
        assert event.actions.state_delta == {"analysis_plan": "LOCATION: file.py"}
        raise RuntimeError("runner interrupted")

    monkeypatch.setitem(NB["evaluate_v19_one"].__globals__, "evaluate_one", runner)
    with pytest.raises(RuntimeError, match="runner interrupted"):
        NB["evaluate_v19_one"](CONFIG, None, None, None, None, tmp_path, 1, 129)
    assert SessionTrace.record_event is original
    assert (
        json.loads((tmp_path / "v19_session_state.json").read_text())[0]["analysis_plan"]
        == "LOCATION: file.py"
    )


def test_notebooks_are_self_contained_and_synchronized():
    import jupytext

    for kind in ("inference", "rescore", "resume"):
        path = EXP / f"{EXP.name}_{kind}"
        source = path.with_suffix(".py").read_text()
        assert "__file__" not in source
        a = jupytext.reads(source, fmt="py:percent")
        b = json.loads(path.with_suffix(".ipynb").read_text())
        assert [(c.cell_type, c.source) for c in a.cells] == [
            (c["cell_type"], "".join(c["source"])) for c in b["cells"]
        ]
        assert len([c for c in a.cells if c.cell_type == "markdown"]) >= 9
        for cell in a.cells:
            if cell.cell_type == "code":
                compile(cell.source, "<notebook>", "exec")
    assert "seed" not in CONFIG["agent"]["sampling"]
