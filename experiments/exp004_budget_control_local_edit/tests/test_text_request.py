"""Text operations through the pinned official parser and the real controller."""

import copy
import hashlib
import json
import re
import sys

import pytest
import test_control as support
from test_control import CONFIG, CONTROL, EXP, NB, git, invoke
from test_parser_progress_guard import bounded_lines, load_official_parser

repo = support.repo


def native(request):
    quote = '<|"|>'
    return (
        f"<|tool_call>call:run_skill_script{{skill_name:{quote}budget-control{quote},"
        f"file_path:{quote}control.py{quote},args:{{request:{quote}{request}{quote}}}}}<tool_call|>"
    )


def execute_text(repo, monkeypatch, request):
    monkeypatch.setattr(sys, "argv", ["control.py", "--request", request])
    return CONTROL.execute(repo, CONFIG["control"], CONTROL.parse_cli, repo.parent / "state")


def test_official_full_tool_extraction_and_all_partial_argument_prefixes(monkeypatch):
    module = load_official_parser()

    def unexpected_array(*args, **kwargs):
        raise AssertionError("Text request invoked array parser")

    monkeypatch.setattr(module, "_parse_gemma4_array", unexpected_array)
    examples = re.findall(r"```text\n(.*?)\n```", (EXP / "skill/SKILL.md").read_text(), re.DOTALL)
    # Brackets and braces belong to code data, including a key=value line inside a block.
    blocks = (
        '<<<<<<< SEARCH\nvalue={"漢字": [1, 2]}\n\n=======\nvalue={"漢字": []}\n\n>>>>>>> REPLACE\n'
    )
    examples.append(
        native("edit\npath=pkg/code.py\n" + blocks)
        .removeprefix("<|tool_call>")
        .removesuffix("<tool_call|>")
    )
    parser = module.Gemma4ToolParser(object())
    for example in examples:
        with bounded_lines():
            result = parser.extract_tool_calls("<|tool_call>" + example + "<tool_call|>", {})
        assert result.tools_called and len(result.tool_calls) == 1
        call = result.tool_calls[0].function
        assert call.name == "run_skill_script"
        arguments = json.loads(call.arguments)
        assert set(arguments) == {"skill_name", "file_path", "args"}
        request = arguments["args"]["request"]
        assert set(arguments["args"]) == {"request"}
        decoded = CONTROL.decode_text_request(request)
        assert decoded["op"] in CONTROL.OPERATIONS
        if "漢字" in request:
            assert decoded["blocks"] == blocks
        # Exercise partial parsing without allowing any infinite loop in this test process.
        raw = example.removeprefix("call:run_skill_script{").removesuffix("}")
        for length in range(len(raw) + 1):
            with bounded_lines():
                module._parse_gemma4_args(raw[:length], partial=True)


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_text_edit_preserves_source_data_and_multiple_blocks(repo, monkeypatch, newline):
    before = 'value={"漢字": [1, 2]}\n\nother = "[x]=y"\n'
    after = 'value={"漢字": []}\n\nother = "[x]=z"\n'
    (repo / "docs_src/example.py").write_text(before)
    request = (
        'edit\npath=docs_src/example.py\n<<<<<<< SEARCH\nvalue={"漢字": [1, 2]}\n\n'
        '=======\nvalue={"漢字": []}\n\n>>>>>>> REPLACE\n'
        '<<<<<<< SEARCH\nother = "[x]=y"\n=======\nother = "[x]=z"\n>>>>>>> REPLACE\n'
    )
    result = execute_text(repo, monkeypatch, request.replace("\n", newline))
    assert result["status"] == "ok" and result["operation"] == 1
    assert (repo / "docs_src/example.py").read_text() == after


def test_text_create_delete_and_literal_equals_in_search(repo, monkeypatch):
    request = 'edit\npath=pkg/new.py\n<<<<<<< SEARCH\n=======\nvalue = {"key": []}\n>>>>>>> REPLACE'
    assert execute_text(repo, monkeypatch, request)["status"] == "ok"
    searched = execute_text(repo, monkeypatch, 'search\npattern=**/*.py\ntext=value = {"key": []}')
    assert searched["status"] == "ok"
    assert CONTROL.decode_text_request("search\npattern=*.py\ntext= a=b ")["text"] == " a=b "
    request = 'edit\npath=pkg/new.py\n<<<<<<< SEARCH\nvalue = {"key": []}\n=======\n>>>>>>> REPLACE'
    assert execute_text(repo, monkeypatch, request)["status"] == "ok"
    assert (repo / "pkg/new.py").read_text() == ""


@pytest.mark.parametrize(
    "payload",
    [
        "",
        "status\nstatus",
        "status\npath=pkg/code.py",
        "status\n\n",
        "read\npath=pkg/code.py\nstart=1",
        "read\npath=pkg/code.py\nstart=1\nend=2\nend=3",
        "read\npath=pkg/code.py\nstart=one\nend=2",
        "status\ncommand=echo BAD",
        "edit\npath=pkg/code.py",
        "edit\npath=pkg/code.py\nblocks=ignored",
        "edit\npath=pkg/code.py\n<<<<<<< SEARCH\n    return 1\n=======\n    return 2",
        "edit\npath=pkg/code.py\n<<<<<<< SEARCH\n    return 1\n"
        "=======\n    return 2\n>>>>>>> REPLACE\nstatus",
        "edit\npath=tests/test_code.py\n<<<<<<< SEARCH\n=======\nx = 1\n>>>>>>> REPLACE",
        "edit\npath=pkg/code.py\n<<<<<<< SEARCH\n    return 1\n"
        "=======\n    return (\n>>>>>>> REPLACE",
        "edit\npath=pkg/code.py\n<<<<<<< SEARCH\nNOT FOUND\n=======\nnew\n>>>>>>> REPLACE",
    ],
)
def test_text_rejections_are_counted_and_leave_files_unchanged(repo, monkeypatch, payload):
    before = {p: p.read_bytes() for p in repo.rglob("*.py")}
    result = execute_text(repo, monkeypatch, payload)
    assert result["status"] == "rejected" and result["operation"] == 1
    assert all(p.read_bytes() == value for p, value in before.items())
    assert invoke(repo, {"op": "status"})["operation"] == 2
    assert git(repo, "status", "--porcelain").stdout == b""


def test_new_revision_resumes_only_same_revision_without_overwriting_old_evidence():
    runtime = CONFIG["runtime"]
    checkpoint = runtime.get("resume_checkpoint")
    if checkpoint:
        assert checkpoint["kernel_version"] == 14
        assert runtime["resume_dir"] == "resume/full_generation_v8_v14"
        source = EXP / f"{EXP.name}_inference.py"
        assert checkpoint["source_sha256"] == hashlib.sha256(source.read_bytes()).hexdigest()
        inventory_path = EXP / checkpoint["file_inventory"]
        assert (
            hashlib.sha256(inventory_path.read_bytes()).hexdigest()
            == checkpoint["file_inventory_sha256"]
        )
        inventory = json.loads(inventory_path.read_text())
        assert inventory["manifest.json"] == checkpoint["manifest_sha256"]
        assert "parser_progress_guard" not in checkpoint
    else:
        assert runtime["resume_dir"] is None
    assert runtime["server_failure_capture"]["enabled"] is True
    assert runtime["server_failure_capture"]["parser_progress_guard"]["enabled"] is False
    assert not any(
        "resume-v9" in value for value in runtime["kaggle"]["inference"]["dataset_sources"]
    )
    old = {"variants": {"budget_control_local_edit": {"summary": {"resolved": 46}}}}
    metrics = {"evidence": {"development_evaluation": copy.deepcopy(old)}}
    config = copy.deepcopy(CONFIG)
    config["runtime"]["raw_call_diagnostic"]["enabled"] = False
    NB["evaluation_proof"](metrics, config)["summary"] = {"new": True}
    assert metrics["evidence"]["development_evaluation"] == old
    assert metrics["evidence"]["generation_revisions"]["v8"]["development_evaluation"]["variants"][
        "budget_control_local_edit"
    ]["summary"] == {"new": True}
