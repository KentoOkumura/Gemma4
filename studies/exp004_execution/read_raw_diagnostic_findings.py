"""Print bounded diagnostic evidence needed for the report."""

import json
from collections import Counter
from pathlib import Path

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
report = json.loads((EXP / "artifacts/raw_diagnostic_v1_analysis.json").read_text())
result = report["task_result"]
print(json.dumps({
    "parser_replay_count": len(report["parser_replays"]),
    "parser_replay_tool_calls": sum(row["tool_calls"] for row in report["parser_replays"]),
    "unparsed_native_calls": report["unparsed_native_calls"],
    "request_errors": [r["error_events"] for r in report["requests"] if r["error_events"]],
    "request_response_event_counts": [
        {"engine_events": key[0], "response_events": key[1], "requests": value}
        for key, value in Counter((r["engine_events"], r["response_events"]) for r in report["requests"]).items()
    ],
    "generation_settings": [
        {key: row["request"].get(key) for key in ("model", "temperature", "top_p", "max_tokens", "max_completion_tokens", "stream", "seed", "thinking_token_budget")}
        for row in report["requests"][:2]
    ],
    "task_result": {key: result.get(key) for key in ("resolved", "state", "outcome", "error_message", "timing", "agent_patch_sha256", "files_changed")},
}, ensure_ascii=False, default=str))
for call in report["calls"]:
    if call["pre_execution_errors"]:
        print(json.dumps({
            key: call[key] for key in ("request_id", "trace_step_id", "arguments", "parser_inputs", "pre_execution_errors")
        }, ensure_ascii=False))
