from __future__ import annotations

import ast
import asyncio
import copy
import json
import re
import runpy
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

EXP = Path(__file__).resolve().parents[1]
CAPTURE = runpy.run_path(str(EXP / "raw_call_capture.py"))
NB = runpy.run_path(str(EXP / f"{EXP.name}_inference.py"), run_name="diagnostic_tests")


def read_records(directory):
    return [
        json.loads(line)
        for path in directory.glob("capture-*.jsonl")
        for line in path.read_text().splitlines()
    ]


def test_full_recording_preserves_raw_text_and_response_identity(tmp_path, monkeypatch):
    monkeypatch.setenv("EXP004_RAW_CAPTURE_DIR", str(tmp_path))
    raw = "<|channel>analysis\n考える<channel|><|tool_call>call:run_skill_script{bad:1}<tool_call|>"
    engine = SimpleNamespace(
        request_id="engine-one",
        finished=True,
        outputs=[
            SimpleNamespace(
                index=0, text=raw, token_ids=[1, 2, 3], finish_reason="stop", stop_reason=None
            )
        ],
    )
    response = {"id": "chat-one", "choices": [{"arguments": {"bad": 1}}]}

    def extract_tool_calls(self, model_output, request):
        assert model_output == raw and request == {"temperature": 0.2}
        return response

    parser = CAPTURE["wrap_parser"](extract_tool_calls)

    async def original(self, request, result_generator, request_id):
        assert request_id == "chat-one"
        async for item in result_generator:
            assert item is engine
            assert parser(None, item.outputs[0].text, request) is response
        return response

    async def generate():
        yield engine

    actual = asyncio.run(
        CAPTURE["wrap_full"](original)(
            None, {"temperature": 0.2}, generate(), request_id="chat-one"
        )
    )
    assert actual is response
    records = read_records(tmp_path)
    assert [r["event"] for r in records] == [
        "request",
        "engine_output",
        "parser_input",
        "parser_output",
        "response",
    ]
    assert {r["request_id"] for r in records} == {"chat-one"}
    assert records[1]["outputs"][0]["text"] == raw
    assert records[1]["outputs"][0]["token_ids"] == [1, 2, 3]
    assert records[2]["inputs"]["model_output"] == raw
    assert records[-1]["response"] == response
    assert CAPTURE["REQUEST_ID"].get() is None


def test_stream_chunks_and_concurrent_request_ids_are_preserved(tmp_path, monkeypatch):
    monkeypatch.setenv("EXP004_RAW_CAPTURE_DIR", str(tmp_path))

    async def original(self, request, result_generator, request_id):
        async for _ in result_generator:
            raise AssertionError("Empty generator expected")
        await asyncio.sleep(0)
        yield f"data: {request_id}\n\n"
        yield "data: [DONE]\n\n"

    wrapped = CAPTURE["wrap_stream"](original)

    async def empty():
        if False:
            yield

    async def one(name):
        return [chunk async for chunk in wrapped(None, {}, empty(), name)]

    async def both():
        return await asyncio.gather(one("a"), one("b"))

    assert asyncio.run(both()) == [
        ["data: a\n\n", "data: [DONE]\n\n"],
        ["data: b\n\n", "data: [DONE]\n\n"],
    ]
    records = read_records(tmp_path)
    for request_id in ("a", "b"):
        rows = [r for r in records if r["request_id"] == request_id]
        assert [r["event"] for r in rows] == [
            "request",
            "response_chunk",
            "response_chunk",
            "response_finished",
        ]
        assert rows[1]["chunk"] == f"data: {request_id}\n\n"


def test_exception_is_not_swallowed_and_context_is_reset(tmp_path, monkeypatch):
    monkeypatch.setenv("EXP004_RAW_CAPTURE_DIR", str(tmp_path))

    async def original(self, request, result_generator, request_id):
        raise ValueError("sentinel")

    with pytest.raises(ValueError, match="sentinel"):
        asyncio.run(CAPTURE["wrap_full"](original)(None, {}, None, "failed"))
    assert read_records(tmp_path)[-1]["error_type"] == "ValueError"
    assert CAPTURE["REQUEST_ID"].get() is None


def test_repair_retains_generation_and_control_settings_and_separates_evidence():
    config = yaml.safe_load((EXP / "config.yaml").read_text())
    with zipfile.ZipFile(EXP / "assets/execution_v3_source.zip") as archive:
        old = yaml.safe_load(archive.read("config.yaml"))
    assert config["agent"] == old["agent"]
    assert config["control"] == old["control"]
    assert config["runtime"]["vllm"] == old["runtime"]["vllm"]
    assert config["candidate"]["instruction"] != old["candidate"]["instruction"]
    assert config["candidate"]["tools"] == old["candidate"]["tools"]
    assert config["candidate"]["skills"] == old["candidate"]["skills"]
    assert config["candidate"]["call_interface"]["operation_location"] == "args.request"
    assert config["candidate"]["call_interface"]["args_type"] == "object_with_single_string_request"
    assert config["comparison"]["revision"] == "v8"
    assert config["candidate"]["evaluation"] == {"max_time_minutes": 7}
    assert config["runtime"]["raw_call_diagnostic"]["id"] == "parser_failure_tasks_text_request_v1"
    # Only prompts and CLI normalization change; the editor and capture stay frozen.
    with zipfile.ZipFile(EXP / "assets/execution_array_call_diagnostic_v1_source.zip") as archive:
        previous_config = yaml.safe_load(archive.read("config.yaml"))
        for name in ("skill/assets/editor.py", "raw_call_capture.py"):
            assert archive.read(name) == (EXP / name).read_bytes()
        for key in ("agent", "control", "inputs", "model"):
            if key in previous_config:
                assert config[key] == previous_config[key]
        assert config["runtime"]["vllm"] == previous_config["runtime"]["vllm"]
    # Retain the earlier comparison against the pre-flat CLI revision.
    current = ast.parse((EXP / "skill/scripts/control.py").read_text())
    with zipfile.ZipFile(EXP / "assets/execution_raw_diagnostic_v1_source.zip") as archive:
        previous = ast.parse(archive.read("skill/scripts/control.py"))
        assert archive.read("raw_call_capture.py") == (EXP / "raw_call_capture.py").read_bytes()
        assert (
            archive.read("skill/assets/editor.py") == (EXP / "skill/assets/editor.py").read_bytes()
        )

    def functions(tree):
        return {
            node.name: ast.dump(node)
            for node in tree.body
            if isinstance(node, ast.FunctionDef)
            and node.name not in {"parse_cli", "decode_text_request", "text_edit_blocks"}
        }

    assert functions(current) == functions(previous)
    tasks = [SimpleNamespace(instance_id=name) for name in ("requests_7505", "other")]
    # Exercise full-generation and the older one-task diagnostic paths explicitly.
    config["runtime"]["raw_call_diagnostic"]["enabled"] = False
    assert config["runtime"]["output_dir"] == "artifacts/full_generation_v8"
    assert NB["select_generation_tasks"](config, tasks) is tasks
    diagnostic_metrics = {"evidence": {"diagnostics": {"saved": {"unchanged": True}}}}
    full_proof = NB["evaluation_proof"](diagnostic_metrics, config)
    full_proof["summary"] = {"full_run": True}
    assert diagnostic_metrics["evidence"]["diagnostics"] == {"saved": {"unchanged": True}}
    config["runtime"]["resume_dir"] = None
    config["runtime"]["raw_call_diagnostic"]["enabled"] = True
    config["runtime"]["raw_call_diagnostic"]["task_ids"] = ["requests_7505"]
    assert NB["select_generation_tasks"](config, tasks) == tasks[:1]
    config["runtime"]["raw_call_diagnostic"]["task_ids"] = ["missing"]
    with pytest.raises(ValueError, match="missing or duplicated"):
        NB["select_generation_tasks"](config, tasks)
    config["runtime"]["raw_call_diagnostic"]["task_ids"] = ["requests_7505"]
    metrics = {"evidence": {"development_evaluation": {"original": "unchanged"}}}
    original = copy.deepcopy(metrics)
    proof = NB["evaluation_proof"](metrics, config)
    proof["summary"] = {"diagnostic_only": True}
    assert (
        metrics["evidence"]["development_evaluation"]
        == original["evidence"]["development_evaluation"]
    )
    assert proof["performance_result"] is False
    config["runtime"]["raw_call_diagnostic"]["enabled"] = False
    assert NB["select_generation_tasks"](config, tasks) is tasks


def test_capture_fails_before_launch_on_changed_plugin(tmp_path):
    config = yaml.safe_load((EXP / "config.yaml").read_text())
    config["runtime"]["raw_call_diagnostic"]["enabled"] = True
    (tmp_path / "raw_call_capture.py").write_text("changed")
    with pytest.raises(ValueError, match="source differs"):
        NB["configure_raw_capture"](config, tmp_path, tmp_path / "session")


def test_missing_plugin_registration_prevents_generation(tmp_path):
    config = yaml.safe_load((EXP / "config.yaml").read_text())
    config["runtime"]["raw_call_diagnostic"]["enabled"] = True
    with pytest.raises(RuntimeError, match="did not install"):
        NB["verify_raw_capture_started"](config, tmp_path)


def test_pinned_parser_outputs_match_with_capture_for_valid_and_malformed_calls(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("EXP004_RAW_CAPTURE_DIR", str(tmp_path))
    source = (EXP / "assets/vllm_gemma4_tool_parser_v0.19.1.py.txt").read_text()
    tree = ast.parse(source)
    functions = [
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name.startswith("_parse_gemma4_")
    ]
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef))
    method = next(node for node in cls.body if getattr(node, "name", "") == "extract_tool_calls")

    class Result:
        def __init__(self, **values):
            self.values = values

        def model_dump(self, mode):
            return CAPTURE["serializable"](self.values)

    namespace = {
        "json": json,
        "STRING_DELIM": '<|"|>',
        "ExtractedToolCallInformation": Result,
        "ToolCall": Result,
        "FunctionCall": Result,
        "ChatCompletionRequest": dict,
    }
    exec(
        compile(ast.Module(body=functions + [method], type_ignores=[]), "pinned", "exec"), namespace
    )
    original = namespace["extract_tool_calls"]
    captured = CAPTURE["wrap_parser"](original)
    parser = SimpleNamespace(
        tool_call_start_token="<|tool_call>",
        tool_call_regex=re.compile(
            r"<\|tool_call>call:([\w\-\.]+)\{(.*?)\}<tool_call\|>", re.DOTALL
        ),
    )
    for arguments in (
        'skill_name:<|"|>budget-control<|"|>,file_path:<|"|>scripts/control.py<|"|>,'
        'args:{request:{op:<|"|>read<|"|>,path:<|"|>漢字.py<|"|>}}',
        'file_path:<|"|>scripts/control.py`,skill_name:<|"|>,args:{request:{op:<|"|>read<|"|>}}',
    ):
        raw = "<|tool_call>call:run_skill_script{" + arguments + "}<tool_call|>"
        expected = original(parser, raw, {}).model_dump(mode="json")
        actual = captured(parser, raw, {}).model_dump(mode="json")
        assert actual == expected
    rows = read_records(tmp_path)
    assert len(rows) == 4
    assert rows[-2]["inputs"]["model_output"] == raw
    parsed = json.loads(rows[-1]["result"]["tool_calls"][0]["function"]["arguments"])
    assert "skill_name" not in parsed
    assert parsed["file_path"] == "scripts/control.py`,skill_name:"
