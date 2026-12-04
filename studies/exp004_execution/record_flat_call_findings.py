"""Record verified failure shapes from the saved version 5 diagnostic only."""

import json
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
ID = "requests_7505_flat_args_v1"
report_path = EXP / "artifacts/flat_call_diagnostic_v1_analysis.json"
report = json.loads(report_path.read_text())
failed = [call for call in report["calls"] if call["pre_execution_errors"]]
shapes = Counter()
for call in failed:
    arguments = call["arguments"]
    raw = "\n".join(call["parser_inputs"])
    if 'file_path:<|"|>scripts/control.py`' in raw:
        assert "skill_name" not in arguments
        assert arguments["file_path"] == "scripts/control.py`,skill_name:"
        shapes["unclosed_file_path_string"] += 1
    else:
        assert set(arguments) == {"args"}
        assert {"skill_name", "file_path"} <= arguments["args"].keys()
        assert arguments["args"]["op"] == "edit"
        shapes["required_outer_keys_inside_args"] += 1
assert shapes == {"unclosed_file_path_string": 1, "required_outer_keys_inside_args": 20}
request_shapes = Counter(
    (row["engine_events"], row["response_events"], len(row["error_events"]))
    for row in report["requests"]
)
assert request_shapes == {(1, 1, 0): 32, (0, 1, 0): 1}
missing = [row["request_id"] for row in report["requests"] if row["engine_events"] == 0]
responses = []
root = EXP / "artifacts/kaggle_inference_v5/artifacts/diagnostics" / ID
for capture in root.glob("sessions/*/raw_calls/capture-*.jsonl"):
    for line in capture.read_text().splitlines():
        row = json.loads(line)
        if row["event"] == "response" and row["request_id"] in missing:
            responses.append(row["response"])
assert len(responses) == 1
assert "Client disconnected" in json.dumps(responses[0])
assert len(report["parser_replays"]) == 30
assert report["http_trace_calls_matched"] == 30
assert not report["unparsed_native_calls"]
path = EXP / "metrics.json"
metrics = json.loads(path.read_text())
proof = metrics["evidence"]["diagnostics"][ID]
assert proof["acceptance_passed"] is False
assert proof["operation_counts"] == {"search": 2, "read": 5}
proof["raw_failure_findings"] = {
    "recorded_at": datetime.now(UTC).isoformat(),
    "analysis": str(report_path.relative_to(EXP)),
    "failure_shapes": dict(shapes),
    "failed_trace_steps": [call["trace_step_id"] for call in failed],
    "edit_requests_rejected_before_execution": 20,
    "edit_operations_executed": 0,
    "requests_with_engine_output_and_response": 32,
    "requests_without_engine_output": 1,
    "response_without_engine_output": responses[0],
    "parser_replays_matched": 30,
    "http_trace_calls_matched": 30,
    "unparsed_native_calls": 0,
    "interpretation": "Malformed raw model arguments remain; flat operation arguments did not satisfy acceptance. Counts agree only for seven executed search/read operations.",
    "full_generation_ready": False,
}
metrics["evidence"].setdefault("call_interface_repair", {})["latest_diagnostic"] = {
    "diagnostic_id": ID,
    "kernel_version": 5,
    "acceptance_passed": False,
    "details": "evidence.diagnostics.requests_7505_flat_args_v1",
}
path.write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n")
print(json.dumps(proof["raw_failure_findings"], ensure_ascii=False, indent=2))
