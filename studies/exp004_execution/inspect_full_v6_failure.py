"""Read the v8 failure and boundedly probe the pinned parser without changing it."""

import ast
import hashlib
import json
import sys
from pathlib import Path

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
OUT = EXP / "artifacts/kaggle_inference_v8/artifacts/full_generation_v6/budget_control_local_edit"
for path in OUT.glob("tasks/*/agent/attempt_001/result.json"):
    result = json.loads(path.read_text())
    print(json.dumps({key: result.get(key) for key in ("instance_id", "state", "outcome", "error_message", "timing")}, ensure_ascii=False))
    for trace_path in path.parent.glob("traces/*.json"):
        trace = json.loads(trace_path.read_text())
        print("trace fields:", list(trace))
        for step in trace.get("steps", [])[-3:]:
            print(json.dumps(step, ensure_ascii=False)[:3500])

source = EXP / "assets/vllm_gemma4_tool_parser_v0.19.1.py.txt"
tree = ast.parse(source.read_text())
functions = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in ("_parse_gemma4_args", "_parse_gemma4_array", "_parse_gemma4_value")]
scope = {"STRING_DELIM": '<|"|>'}
exec(compile(ast.Module(body=functions, type_ignores=[]), str(source), "exec"), scope)

def bounded_parse(text):
    ticks = 0
    state = {}
    def guard(frame, event, arg):
        nonlocal ticks
        if event == "line" and frame.f_code.co_filename == str(source):
            ticks += 1
            if ticks > 5000:
                state.update(function=frame.f_code.co_name, line=frame.f_lineno,
                             index=frame.f_locals.get("i"), input=frame.f_locals.get("arr_str"))
                raise TimeoutError("Bounded parser instruction count exceeded")
        return guard
    try:
        sys.settrace(guard)
        result = scope["_parse_gemma4_args"](text)
        return {"terminated": True, "result": result}
    except TimeoutError:
        return {"terminated": False, "state": state}
    finally:
        sys.settrace(None)

cases = [
    'args:[<|"|>--op<|"|>,<|"|>read<|"|>]',
    'args:[[<|"|>]<|"|>]]',
    'args:[[<|"|>a]b<|"|>]]',
    'args:[<|"|>--op<|"|>,<|"|>read`],skill_name:<|"|>budget-control<|"|>',
]
probes = [{"input": case, **bounded_parse(case)} for case in cases]
for probe in probes:
    print("parser_probe:", json.dumps(probe, ensure_ascii=False))
report = {
    "parser_source": str(source.relative_to(EXP)),
    "parser_source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
    "method": "Exact pinned parser functions, stopped after 5000 Python line events",
    "probes": probes,
    "v8_failure_input_available": False,
    "v8_root_cause_confirmed": False,
    "note": "The synthetic nested-array case reproduces a non-advancing loop; v8 final raw output and server stack are unavailable.",
}
(EXP / "artifacts/v8_parser_probe.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
