from __future__ import annotations

import ast
import hashlib
import json
import runpy
from pathlib import Path

import pytest
import yaml

EXP = Path(__file__).resolve().parents[1]
CONFIG = yaml.safe_load((EXP / "config.yaml").read_text())
NB = runpy.run_path(str(EXP / f"{EXP.name}_inference.py"), run_name="call_interface_tests")
CONTROL = runpy.run_path(str(EXP / "skill/scripts/control.py"), run_name="request_decoder_tests")


def official_argument_parser():
    reference = CONFIG["call_interface_reference"]
    source = (EXP / reference["source"]).read_bytes()
    assert hashlib.sha256(source).hexdigest() == reference["source_sha256"]
    tree = ast.parse(source)
    names = {"_parse_gemma4_value", "_parse_gemma4_args", "_parse_gemma4_array"}
    functions = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
    assert len(functions) == 3
    namespace = {"STRING_DELIM": '<|"|>'}
    code = compile(ast.Module(body=functions, type_ignores=[]), reference["source"], "exec")
    exec(code, namespace)
    return namespace["_parse_gemma4_args"]


def test_pinned_gemma4_parser_and_adk_dict_serialization_keep_multiline_edit_data():
    parse = official_argument_parser()
    quote = '<|"|>'
    blocks = (
        '<<<<<<< SEARCH\nvalue = {"key": "old"}\n=======\n'
        'value = {"key": "漢字"}\n>>>>>>> REPLACE\n'
    )
    raw = (
        f"skill_name:{quote}budget-control{quote},"
        f"file_path:{quote}scripts/control.py{quote},"
        f"args:{{request:{{op:{quote}edit{quote},path:{quote}pkg/code.py{quote},"
        f"blocks:{quote}{blocks}{quote}}}}}"
    )
    arguments = parse(raw)
    assert set(arguments) == {"skill_name", "file_path", "args"}
    assert arguments["skill_name"] == "budget-control"
    assert arguments["file_path"] == "scripts/control.py"
    operation = arguments["args"]["request"]
    # Google ADK's pinned wrapper renders option values with str(v).
    assert CONTROL["decode_request"](str(operation)) == operation
    assert operation["blocks"] == blocks
    assert CONTROL["decode_request"](json.dumps(operation)) == operation


@pytest.mark.parametrize(
    "payload",
    [
        "[{'op':'status'}]",
        "{'op':'status','extra':(1,2)}",
        "{'op':'status','extra':{1,2}}",
        "{'op':'status','extra':b'bytes'}",
        "{1:'status'}",
        '{"op":"status","extra":NaN}',
        "{'op':'status','extra':None.__class__}",
        "dict(op='status')",
    ],
)
def test_non_json_data_and_python_expressions_are_rejected(payload):
    with pytest.raises(CONTROL["Rejected"]):
        CONTROL["decode_request"](payload)


def test_request_decode_never_executes_a_call(tmp_path):
    marker = tmp_path / "executed"
    payload = "{'op':__import__('pathlib').Path(" + repr(str(marker)) + ").write_text('bad')}"
    with pytest.raises(CONTROL["Rejected"]):
        CONTROL["decode_request"](payload)
    assert not marker.exists()


def test_submit_is_not_charged_and_pre_execution_errors_are_reconciled(tmp_path):
    trace_dir = tmp_path / "traces"
    trace_dir.mkdir()
    response = {
        "budget_control": {
            "operation": 1,
            "op": "edit",
            "status": "rejected",
            "error": "SEARCH text not found",
            "state": {"body_changed": False},
        }
    }
    steps = [
        {
            "tool_calls": [{"function_name": "run_skill_script"}],
            "observation": {
                "content": json.dumps(
                    {
                        "error_code": "INVALID_ARGUMENTS",
                        "error": "Argument 'skill_name' is required.",
                    }
                )
            },
        },
        {
            "tool_calls": [
                {
                    "function_name": "run_skill_script",
                    "arguments": {"args": {"request": {"op": "edit"}}},
                }
            ],
            "observation": {"content": json.dumps({"stdout": json.dumps(response)})},
        },
        {"tool_calls": [{"function_name": "submit_patch"}]},
    ]
    (trace_dir / "trace_fake.json").write_text(json.dumps({"steps": steps}))
    evidence = NB["inspect_control_trace"](tmp_path, 1)
    assert evidence["internal_operations"] == 1 and evidence["script_requests"] == 2
    assert evidence["pre_execution_script_errors"] == {"INVALID_ARGUMENTS": 1}
    assert evidence["submit_requests"] == 1 and not evidence["submit_is_officially_budgeted"]
    assert not evidence["counting_differences"] and evidence["control_established"]
    assert evidence["rejected_edits"] == 1 and evidence["budget_rejected_edits"] == 0
    response["budget_control"]["error"] = "Reserve the final official operation for submit_patch"
    steps[1]["observation"]["content"] = json.dumps({"stdout": json.dumps(response)})
    (trace_dir / "trace_fake.json").write_text(json.dumps({"steps": steps}))
    assert NB["inspect_control_trace"](tmp_path, 1)["budget_rejected_edits"] == 1


def test_executed_baseline_source_and_archive_are_immutable():
    frozen = json.loads((EXP / "assets/execution_v2_source_manifest.json").read_text())
    archive_sha = hashlib.sha256((EXP / "assets/execution_v2_source.zip").read_bytes()).hexdigest()
    control_sha = hashlib.sha256((EXP / f"{EXP.name}_control.py").read_bytes()).hexdigest()
    assert archive_sha == frozen["archive_sha256"]
    assert control_sha == CONFIG["comparison"]["baseline_source_sha256"]
    assert CONFIG["comparison"]["revision"] == "v8"
