"""Join immutable v4 engine/parser/HTTP records to official task trace calls."""

import argparse
import ast
import hashlib
import json
import re
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
parser = argparse.ArgumentParser()
parser.add_argument("--kernel-version", type=int, default=4)
parser.add_argument("--diagnostic-id", default="requests_7505_raw_v1")
parser.add_argument("--analysis-name", default="raw_diagnostic_v1_analysis.json")
args = parser.parse_args()
assert "/" not in args.diagnostic_id and "/" not in args.analysis_name
DOWNLOAD = EXP / f"artifacts/kaggle_inference_v{args.kernel_version}"
ROOT = DOWNLOAD / "artifacts/diagnostics" / args.diagnostic_id
audit = json.loads((DOWNLOAD / "download_audit.json").read_text())
for name, digest in audit["files_sha256"].items():
    assert hashlib.sha256((DOWNLOAD / name).read_bytes()).hexdigest() == digest, name
raw_dir = ROOT / "sessions" / audit["session"] / "raw_calls"
records = sorted(
    (json.loads(line) for path in raw_dir.glob("capture-*.jsonl") for line in path.read_text().splitlines()),
    key=lambda row: row["recorded_at"],
)
by_request = defaultdict(list)
for row in records:
    if row["request_id"] is not None:
        by_request[row["request_id"]].append(row)
traces = list(ROOT.glob("tasks/*/agent/attempt_001/traces/trace_*.json"))
assert len(traces) == 1
trace = json.loads(traces[0].read_text())
trace_calls = [(step, call) for step in trace["steps"] for call in step.get("tool_calls", [])]

source = (EXP / "assets/vllm_gemma4_tool_parser_v0.19.1.py.txt").read_bytes()
config = json.loads((raw_dir / "capture_config.json").read_text())
assert hashlib.sha256(source).hexdigest() == config["vllm_source_sha256"]["parser"]
tree = ast.parse(source)
functions = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name.startswith("_parse_gemma4_")]
namespace = {"STRING_DELIM": '<|"|>'}
exec(compile(ast.Module(body=functions, type_ignores=[]), "pinned_gemma4", "exec"), namespace)
parse_arguments = namespace["_parse_gemma4_args"]
native_pattern = re.compile(r"<\|tool_call>call:([\w\-\.]+)\{(.*?)\}<tool_call\|>", re.DOTALL)


def unpack(value):
    if isinstance(value, str):
        try:
            return unpack(json.loads(value))
        except (ValueError, TypeError):
            return value
    if isinstance(value, dict):
        return {key: unpack(item) for key, item in value.items()}
    if isinstance(value, list):
        return [unpack(item) for item in value]
    return value


def dictionaries(value):
    if isinstance(value, dict):
        yield value
        for item in value.values():
            yield from dictionaries(item)
    elif isinstance(value, list):
        for item in value:
            yield from dictionaries(item)


http_calls = []
request_summary = []
replays = []
unparsed_native_calls = []
for request_id, rows in by_request.items():
    requests = [row for row in rows if row["event"] == "request"]
    assert len(requests) == 1, request_id
    assert requests[0]["mode"] == "full", "Streaming run needs delta assembly before trace matching"
    engine = [row for row in rows if row["event"] == "engine_output"]
    responses = [row for row in rows if row["event"] == "response"]
    parser_inputs = [row for row in rows if row["event"] == "parser_input"]
    parser_outputs = [row for row in rows if row["event"] == "parser_output"]
    assert len(parser_inputs) == len(parser_outputs), request_id
    raw_texts = [out["text"] for row in engine for out in row["outputs"]]
    parsed_calls = []
    for before, after in zip(parser_inputs, parser_outputs, strict=True):
        assert before["method"] == "extract_tool_calls"
        text = before["inputs"]["model_output"]
        assert any(text in raw for raw in raw_texts), "Parser input is not a raw engine substring"
        matches = native_pattern.findall(text)
        replayed = [{"name": name, "arguments": parse_arguments(args)} for name, args in matches]
        actual = [
            {"name": call["function"]["name"], "arguments": json.loads(call["function"]["arguments"])}
            for call in after["result"]["tool_calls"]
        ]
        assert replayed == actual, request_id
        if "<|tool_call>" in text and not actual:
            unparsed_native_calls.append({
                "request_id": request_id, "parser_input": text,
                "parser_result": after["result"],
            })
        parsed_calls.extend(actual)
        replays.append({"request_id": request_id, "tool_calls": len(actual), "exact_match": True})
    response_calls = []
    for response in responses:
        for choice in response["response"].get("choices", []):
            for call in choice["message"].get("tool_calls") or []:
                response_calls.append({
                    "name": call["function"]["name"],
                    "arguments": json.loads(call["function"]["arguments"]),
                })
                http_calls.append({
                    "request_id": request_id, "http_tool_call_id": call["id"],
                    "name": call["function"]["name"],
                    "arguments": json.loads(call["function"]["arguments"]),
                    "raw_engine_texts": raw_texts,
                    "parser_inputs": [r["inputs"]["model_output"] for r in parser_inputs],
                    "parser_results": [r["result"] for r in parser_outputs],
                })
    assert parsed_calls == response_calls, ("Parser/HTTP mismatch", request_id)
    request_summary.append({
        "request_id": request_id, "request": requests[0]["request"],
        "engine_events": len(engine), "response_events": len(responses),
        "finish_reasons": [out["finish_reason"] for row in engine for out in row["outputs"]],
        "parser_events": len(parser_inputs),
        "error_events": [r for r in rows if r["event"] == "request_error"],
    })

assert len(http_calls) == len(trace_calls), (len(http_calls), len(trace_calls))
errors = Counter()
for http, (step, call) in zip(http_calls, trace_calls, strict=True):
    assert http["name"] == call["function_name"]
    assert http["arguments"] == call["arguments"], (http["request_id"], step["step_id"])
    observation = unpack(step.get("observation", {}))
    pre_errors = [
        obj for obj in dictionaries(observation)
        if obj.get("error_code") in {"INVALID_ARGUMENTS", "SKILL_NOT_FOUND", "SCRIPT_NOT_FOUND"}
    ]
    for error in pre_errors:
        errors[error["error_code"]] += 1
    http.update(trace_step_id=step["step_id"], trace_tool_call_id=call["tool_call_id"],
                observation=observation, pre_execution_errors=pre_errors)
result_path = next(ROOT.glob("tasks/*/agent/attempt_001/result.json"))
result = json.loads(result_path.read_text())
report = {
    "observed_at": datetime.now(UTC).isoformat(), "kernel_version": args.kernel_version,
    "task_id": "requests_7505", "performance_result": False,
    "download_audit": str((DOWNLOAD / "download_audit.json").relative_to(EXP)),
    "capture_records": len(records), "model_requests": len(by_request),
    "http_trace_calls_matched": len(http_calls),
    "script_requests": sum(call["name"] == "run_skill_script" for call in http_calls),
    "pre_execution_errors": dict(errors), "parser_replays": replays,
    "unparsed_native_calls": unparsed_native_calls,
    "raw_engine_to_parser_substrings_verified": True,
    "requests": request_summary, "calls": http_calls,
    "task_result": result,
}
destination = EXP / "artifacts" / args.analysis_name
destination.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
print(json.dumps({
    key: report[key] for key in ("capture_records", "model_requests", "http_trace_calls_matched", "script_requests", "pre_execution_errors")
}, ensure_ascii=False))
for call in http_calls:
    if call["pre_execution_errors"]:
        print(json.dumps({
            key: call[key] for key in ("request_id", "trace_step_id", "name", "arguments", "parser_inputs", "pre_execution_errors")
        }, ensure_ascii=False))
        break
