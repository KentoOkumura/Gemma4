from __future__ import annotations
import __future__

import ast
import copy
import hashlib
import json
import logging
import os
import re
import runpy
import sys
from contextlib import contextmanager
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest
import yaml

EXP = Path(__file__).resolve().parents[1]
SOURCE = EXP / "assets/vllm_gemma4_tool_parser_v0.19.1.py.txt"
GUARD = runpy.run_path(str(EXP / "parser_progress_guard.py"))
CAPTURE = runpy.run_path(str(EXP / "raw_call_capture.py"))
NB = runpy.run_path(str(EXP / f"{EXP.name}_inference.py"), run_name="parser_guard_tests")
FIXTURE = json.loads((EXP / "assets/parser_nonprogress_v9.json").read_text())


class LineBudgetExceeded(BaseException):
    pass


@contextmanager
def bounded_lines(limit=10000):
    previous = sys.gettrace()
    count = 0

    def trace(frame, event, arg):
        nonlocal count
        if event == "line" and frame.f_code.co_filename == str(SOURCE):
            count += 1
            if count > limit:
                raise LineBudgetExceeded()
        return trace

    try:
        sys.settrace(trace)
        yield
    finally:
        sys.settrace(previous)


class ProtocolValue(SimpleNamespace):
    def model_dump(self, **kwargs):
        return {key: value for key, value in vars(self).items() if value is not None}


class ParserBase:
    def __init__(self, tokenizer, tools=None):
        self.model_tokenizer = tokenizer
        self.vocab = {"<|tool_call>": 1, "<tool_call|>": 2}


def load_official_parser():
    """Execute the pinned parser source with only vLLM protocol dependencies stubbed."""
    module = ModuleType("saved_gemma4_parser")
    module.__file__ = str(SOURCE)
    module.__dict__.update(
        json=json,
        re=re,
        logger=logging.getLogger("parser_guard_test"),
        ToolParser=ParserBase,
        make_tool_call_id=lambda **kwargs: "call-id",
        find_common_prefix=lambda a, b: os.path.commonprefix([a, b]),
        **{
            name: ProtocolValue
            for name in (
                "ExtractedToolCallInformation",
                "ToolCall",
                "FunctionCall",
                "DeltaMessage",
                "DeltaToolCall",
                "DeltaFunctionCall",
            )
        },
    )
    tree = ast.parse(SOURCE.read_bytes())
    tree.body = [node for node in tree.body if not isinstance(node, (ast.Import, ast.ImportFrom))]
    tree.body = [
        node
        for node in tree.body
        if not (isinstance(node, ast.Assign) and getattr(node.targets[0], "id", None) == "logger")
    ]
    exec(
        compile(tree, str(SOURCE), "exec", flags=__future__.annotations.compiler_flag),
        module.__dict__,
    )
    return module


def install(module, records):
    GUARD["install_progress_guard"](
        module,
        FIXTURE["parser_source_sha256"],
        lambda event, **fields: records.append({"event": event, **fields}),
    )


def test_exact_saved_input_hangs_original_but_returns_official_fallback_after_guard():
    assert hashlib.sha256(SOURCE.read_bytes()).hexdigest() == FIXTURE["parser_source_sha256"]
    raw = FIXTURE["model_output"]
    assert hashlib.sha256(raw.encode()).hexdigest() == FIXTURE["model_output_sha256"]
    original = load_official_parser().Gemma4ToolParser(object())
    with pytest.raises(LineBudgetExceeded), bounded_lines():
        original.extract_tool_calls(raw, {})

    module = load_official_parser()
    records = []
    install(module, records)
    parser = module.Gemma4ToolParser(object())
    with bounded_lines():
        result = parser.extract_tool_calls(raw, {})
        good = parser.extract_tool_calls(
            '<|tool_call>call:run_skill_script{args:[<|"|>--op<|"|>,<|"|>read<|"|>]}<tool_call|>',
            {},
        )
    assert result.tools_called is False and result.tool_calls == [] and result.content == raw
    assert good.tools_called is True
    assert json.loads(good.tool_calls[0].function.arguments) == {"args": ["--op", "read"]}
    assert records[-1]["event"] == "parser_nonprogress"
    assert records[-1]["index"] == 133
    assert records[-1]["array_input"][133] == "]"
    assert records[-1]["partial"] is True


@pytest.mark.parametrize("partial", [False, True])
@pytest.mark.parametrize("value", ["]", "1,]", "[1],]"])
def test_nonadvancing_arrays_raise_without_consuming_or_repairing_input(value, partial):
    module = load_official_parser()
    records = []
    install(module, records)
    with pytest.raises(GUARD["ParserNonProgressError"]), bounded_lines():
        module._parse_gemma4_array(value, partial=partial)
    assert records[-1]["event"] == "parser_nonprogress"


@pytest.mark.parametrize(
    "arguments",
    [
        "",
        "count:42,flag:true,empty:null",
        "missing:",
        "value:unfinished",
        'name:<|"|>日本語 [{]} , :<|"|>',
        'args:[<|"|>--op<|"|>,<|"|>read<|"|>,<|"|>--path<|"|>,<|"|>x.py<|"|>]',
        'nested:{key:<|"|>a } [ ]<|"|>},items:[1,false,null,[2,3],{v:4}]',
        'args:[<|"|>文字列中の ] [ { }<|"|>,<|"|>改行\n保持<|"|>]',
        'args:[<|"|>unterminated',
    ],
)
def test_terminating_results_match_for_full_input_and_every_streaming_prefix(arguments):
    original = load_official_parser()
    guarded = load_official_parser()
    records = []
    install(guarded, records)
    for length in range(len(arguments) + 1):
        for partial in (False, True):
            with bounded_lines():
                expected = original._parse_gemma4_args(arguments[:length], partial=partial)
                actual = guarded._parse_gemma4_args(arguments[:length], partial=partial)
            assert actual == expected
    assert [row["event"] for row in records] == ["parser_progress_guard_installed"]


def test_streaming_error_returns_and_next_request_works():
    module = load_official_parser()
    records = []
    install(module, records)
    parser = module.Gemma4ToolParser(object())
    raw = FIXTURE["model_output"]
    start = "<|tool_call>"
    with bounded_lines():
        parser.extract_tool_calls_streaming("", start, start, [], [1], [1], {})
        result = parser.extract_tool_calls_streaming(start, raw, raw[len(start) :], [1], [], [], {})
        partial_result = parser._emit_argument_diff(FIXTURE["argument_text"])
        next_parser = module.Gemma4ToolParser(object())
        next_parser.extract_tool_calls_streaming("", start, start, [], [1], [1], {})
        good = "<|tool_call>call:f{value:42}<tool_call|>"
        success = next_parser.extract_tool_calls_streaming(
            start, good, good[len(start) :], [1], [], [], {}
        )
    assert result is None and partial_result is None
    assert success.tool_calls[0].function["arguments"] == '{"value": 42}'
    assert sum(row["event"] == "parser_nonprogress" for row in records) == 2


def test_guard_records_the_same_request_id_and_rejects_changed_source(tmp_path, monkeypatch):
    monkeypatch.setenv("EXP004_RAW_CAPTURE_DIR", str(tmp_path))
    module = load_official_parser()
    with pytest.raises(RuntimeError, match="pinned parser"):
        GUARD["install_progress_guard"](module, "wrong", CAPTURE["record"])
    GUARD["install_progress_guard"](module, FIXTURE["parser_source_sha256"], CAPTURE["record"])
    installed = module._parse_gemma4_array
    GUARD["install_progress_guard"](module, FIXTURE["parser_source_sha256"], CAPTURE["record"])
    assert installed is module._parse_gemma4_array
    token = CAPTURE["REQUEST_ID"].set("request-fixture")
    try:
        with bounded_lines():
            module.Gemma4ToolParser(object()).extract_tool_calls(FIXTURE["model_output"], {})
    finally:
        CAPTURE["REQUEST_ID"].reset(token)
    rows = [
        json.loads(line)
        for path in tmp_path.glob("capture-*.jsonl")
        for line in path.read_text().splitlines()
    ]
    assert rows[-1]["request_id"] == "request-fixture"
    assert rows[-1]["event"] == "parser_nonprogress"


def test_runtime_requires_guard_registration_and_matching_bytes(tmp_path, monkeypatch):
    config = yaml.safe_load((EXP / "config.yaml").read_text())
    guard = config["runtime"]["server_failure_capture"]["parser_progress_guard"]
    # The current text interface uses the official parser; retain the older guard regression.
    assert guard["enabled"] is False
    guard["enabled"] = True
    monkeypatch.setenv("EXP004_RAW_CAPTURE_DIR", "unused")
    monkeypatch.setenv("EXP004_RAW_CAPTURE_SOURCE_SHA256", "unused")
    monkeypatch.setenv("EXP004_SERVER_CAPTURE_CONFIG", "unused")
    NB["configure_raw_capture"](config, EXP, tmp_path)
    diagnostic = config["runtime"]["raw_call_diagnostic"]
    raw = tmp_path / "raw_calls"
    rows = [
        {"event": "capture_installed", "capture_source_sha256": diagnostic["capture_source_sha256"]}
    ]
    (raw / "capture-1.jsonl").write_text(json.dumps(rows[0]) + "\n")
    (raw / "server-capture-1.json").write_text("{}")
    with pytest.raises(RuntimeError, match="Parser progress guard did not install"):
        NB["verify_raw_capture_started"](config, tmp_path)
    rows.append(
        {
            "event": "parser_progress_guard_installed",
            "guard_source_sha256": guard["source_sha256"],
            "parser_source_sha256": diagnostic["vllm_source_sha256"]["parser"],
        }
    )
    (raw / "capture-1.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows))
    NB["verify_raw_capture_started"](config, tmp_path)
    changed = copy.deepcopy(config)
    changed["runtime"]["server_failure_capture"]["parser_progress_guard"]["source_sha256"] = "wrong"
    with pytest.raises(ValueError, match="Parser progress guard source differs"):
        NB["configure_raw_capture"](changed, EXP, tmp_path)
    changed["runtime"]["server_failure_capture"]["enabled"] = False
    with pytest.raises(ValueError, match="requires server failure capture"):
        NB["configure_raw_capture"](changed, EXP, tmp_path)


@pytest.mark.parametrize("change", [None, "unapproved", "guard", "model"])
def test_resume_allows_only_the_pinned_parser_transition(tmp_path, change):
    previous = tmp_path / "previous"
    previous.mkdir()
    old = {"source_sha256": "old-source", "config_sha256": "old-config", "model": "fixed"}
    NB["initialize_checkpoint"](previous, old)
    task = SimpleNamespace(instance_id="saved", repo="repo")
    directory = NB["begin_attempt"](previous, task)
    NB["atomic_json"](
        directory / "result.json", {"instance_id": "saved", "state": "finished", "resolved": False}
    )
    NB["seal_checkpoint"](previous)
    guard = {"enabled": True, "revision": "array_progress_guard_v1", "source_sha256": "pinned"}
    upgrade = {
        **old,
        "manifest_sha256": NB["sha256_file"](previous / "manifest.json"),
        "parser_progress_guard": guard,
        "reason": "Authorized parser nonprogress remedy",
    }
    current = {
        **old,
        "source_sha256": "new-source",
        "config_sha256": "new-config",
        "parser_progress_guard": guard,
    }
    if change == "unapproved":
        upgrade.pop("parser_progress_guard")
    elif change == "guard":
        current["parser_progress_guard"] = {**guard, "source_sha256": "different"}
    elif change == "model":
        current["model"] = "different"
    target = tmp_path / "current"
    target.mkdir()
    if change:
        with pytest.raises(ValueError):
            NB["initialize_checkpoint"](target, current, previous, upgrade)
    else:
        NB["initialize_checkpoint"](target, current, previous, upgrade)
        assert NB["checkpoint_inventory"](target) == NB["checkpoint_inventory"](previous)
        manifest = json.loads((target / "manifest.json").read_text())
        assert manifest["contract"]["parser_progress_guard"] == guard
        assert manifest["resume_history"][0]["previous_manifest"]["contract"] == old
        assert manifest["resume_history"][0]["reason"] == upgrade["reason"]


def test_comparison_rejects_different_parser_and_mixed_resume_history():
    compare = runpy.run_path(str(EXP / "compare_runs.py"))["verify_parser_conditions"]
    original = {"contract": {}}
    patched = {"contract": {"parser_progress_guard": {"enabled": True}}}
    compare([original, original])
    compare([patched, patched])
    with pytest.raises(ValueError, match="parser conditions differ"):
        compare([original, patched])
    resumed = {**patched, "resume_history": [{"previous_manifest": original}]}
    with pytest.raises(ValueError, match="parser conditions differ"):
        compare([patched, resumed])
