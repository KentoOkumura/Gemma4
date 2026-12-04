"""Replay only the saved parser input under a bounded Python line-event limit."""

import ast
import hashlib
import json
import re
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
ROOT = EXP / "artifacts/kaggle_inference_v9"
audit = json.loads((ROOT / "download_failure_audit.json").read_text())
OUT = ROOT / "artifacts/full_generation_v6/budget_control_local_edit"
SESSION = OUT / "sessions" / audit["session"]
rows = [json.loads(line) for line in (SESSION / "raw_calls/capture-197.jsonl").read_text().splitlines()]
last_input = next(row for row in reversed(rows) if row["event"] == "parser_input")
request_id = last_input["request_id"]
request_rows = [row for row in rows if row["request_id"] == request_id]
text = last_input["inputs"]["model_output"]
source = EXP / "assets/vllm_gemma4_tool_parser_v0.19.1.py.txt"
capture_config = json.loads((SESSION / "raw_calls/capture_config.json").read_text())
assert hashlib.sha256(source.read_bytes()).hexdigest() == capture_config["raw_call_diagnostic"]["vllm_source_sha256"]["parser"]
tree = ast.parse(source.read_text())
functions = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in ("_parse_gemma4_args", "_parse_gemma4_array", "_parse_gemma4_value")]
scope = {"STRING_DELIM": '<|"|>'}
exec(compile(ast.Module(body=functions, type_ignores=[]), str(source), "exec"), scope)
regex = re.compile(r"<\|tool_call>call:([\w\-\.]+)\{(.*?)\}<tool_call\|>", re.DOTALL)

def bounded_parse(value):
    ticks = 0
    state = {}
    repeated = Counter()
    def guard(frame, event, arg):
        nonlocal ticks
        if event == "line" and frame.f_code.co_filename == str(source):
            ticks += 1
            if frame.f_code.co_name == "_parse_gemma4_array":
                repeated[(frame.f_lineno, frame.f_locals.get("i"))] += 1
            if ticks > 5000:
                state.update(function=frame.f_code.co_name, line=frame.f_lineno,
                             index=frame.f_locals.get("i"), input=frame.f_locals.get("arr_str"))
                raise TimeoutError("Bounded parser instruction count exceeded")
        return guard
    try:
        sys.settrace(guard)
        result = scope["_parse_gemma4_args"](value)
        return {"terminated": True, "result": result}
    except TimeoutError:
        return {"terminated": False, "state": state,
                "repeated_array_states": [{"line": key[0], "index": key[1], "visits": n} for key, n in repeated.most_common(8)]}
    finally:
        sys.settrace(None)

matches = regex.findall(text)
assert matches
probes = [{"function": name, "exact_argument_text": value, **bounded_parse(value)} for name, value in matches]
health = [json.loads(line) for line in (SESSION / "server_health.jsonl").read_text().splitlines()]
failure = json.loads((SESSION / "server_failure.json").read_text())
report = {
    "observed_at": datetime.now(UTC).isoformat(), "kernel_version": 9,
    "source_sha256_verified": audit["source_sha256_verified"],
    "raw_files_sha256_verified": audit["raw_files_sha256_verified"],
    "last_parser_input": last_input,
    "last_request_events": [{key: row.get(key) for key in ("event", "recorded_at", "pid", "request_id")} for row in request_rows],
    "health_failure": health[-1], "server_process_returncode": failure["process_returncode"],
    "stack": (SESSION / "raw_calls/server-stack-197.log").read_text(),
    "parser_source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
    "exact_saved_input_probes": probes,
    "exact_input_nonadvancing_loop_reproduced": any(not probe["terminated"] for probe in probes),
    "parser_output_for_last_input_present": any(row["event"] == "parser_output" for row in request_rows),
    "response_for_last_input_present": any(row["event"] == "response" for row in request_rows),
}
(EXP / "artifacts/v9_failure_readout.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
print(json.dumps({key: report[key] for key in ("health_failure", "last_request_events", "exact_saved_input_probes", "parser_output_for_last_input_present", "response_for_last_input_present")}, ensure_ascii=False, indent=2))
