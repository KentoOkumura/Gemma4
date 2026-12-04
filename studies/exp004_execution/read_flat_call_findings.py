"""Summarize the saved flat-call run without printing full prompts or source files."""

import json
from collections import Counter
from pathlib import Path

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
report = json.loads((EXP / "artifacts/flat_call_diagnostic_v1_analysis.json").read_text())
failures = [call for call in report["calls"] if call["pre_execution_errors"]]
shapes = Counter()
for call in failures:
    args = call["arguments"]
    raw = "\n".join(call["parser_inputs"])
    shape = (
        tuple(sorted(args)),
        str(args.get("file_path")),
        str(args.get("skill_name")),
        'file_path:<|"|>scripts/control.py`' in raw,
    )
    shapes[shape] += 1
print("Error shapes:")
for shape, count in shapes.items():
    print(json.dumps({"count": count, "shape": shape}, ensure_ascii=False))
print("Failed steps:", [c["trace_step_id"] for c in failures])
print("Request engine/response/error counts:", dict(Counter((r["engine_events"], r["response_events"], len(r["error_events"])) for r in report["requests"])))
print("Parser replays:", len(report["parser_replays"]))
print("Unparsed native calls:", len(report["unparsed_native_calls"]))
result = report["task_result"]
control = result["control_evidence"]
print("Timing:", result["timing"])
print("Rejected operations:", [{k: r.get(k) for k in ("operation", "op", "error")} for r in control["responses"] if r["status"] == "rejected"])
metrics = json.loads((EXP / "metrics.json").read_text())
run = metrics["evidence"]["execution_runs"]["inference_v5_diagnostic"]
print("Notebook seconds:", run["notebook_runtime_seconds"])
print("Summary:", {k: report[k] for k in ("capture_records", "model_requests", "http_trace_calls_matched", "script_requests", "pre_execution_errors")})
print("Flat script calls:", metrics["evidence"]["diagnostics"]["requests_7505_flat_args_v1"]["flat_script_requests"])
for call in (failures[1], failures[-1]):
    print("Example:", json.dumps({k: call[k] for k in ("trace_step_id", "arguments", "parser_inputs")}, ensure_ascii=False))
for request in report["requests"]:
    if request["engine_events"] != 1:
        print("No engine request:", {k: request[k] for k in ("request_id", "engine_events", "response_events", "parser_events", "error_events")})
        root = EXP / "artifacts/kaggle_inference_v5/artifacts/diagnostics/requests_7505_flat_args_v1"
        for path in root.glob("sessions/*/raw_calls/capture-*.jsonl"):
            for line in path.read_text().splitlines():
                row = json.loads(line)
                if row["request_id"] == request["request_id"] and row["event"] == "response":
                    print("Response without engine:", row["response"])
print("Nested failed ops:", dict(Counter(c["arguments"]["args"].get("op") for c in failures[1:])))
print("Nested fixed keys:", dict(Counter((c["arguments"]["args"].get("file_path"), c["arguments"]["args"].get("skill_name")) for c in failures[1:])))
