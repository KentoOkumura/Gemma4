"""Replay the saved v9 parser inputs; no model generation or task retry."""

import json
import runpy
from datetime import UTC, datetime
from pathlib import Path

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
ROOT = EXP / "artifacts/kaggle_inference_v9"
audit = json.loads((ROOT / "download_failure_audit.json").read_text())
session = ROOT / "artifacts/full_generation_v6/budget_control_local_edit/sessions" / audit["session"]
helpers = runpy.run_path(str(EXP / "tests/test_parser_progress_guard.py"))
module = helpers["load_official_parser"]()
events = []
helpers["install"](module, events)
rows = [json.loads(line) for line in (session / "raw_calls/capture-197.jsonl").read_text().splitlines()]
outputs = {row["request_id"]: row["result"] for row in rows if row["event"] == "parser_output"}
matched = 0
recovered = []
for row in rows:
    if row["event"] != "parser_input":
        continue
    assert row["method"] == "extract_tool_calls"
    raw = row["inputs"]["model_output"]
    with helpers["bounded_lines"](100000):
        result = module.Gemma4ToolParser(object()).extract_tool_calls(raw, {})
    if row["request_id"] in outputs:
        old = outputs[row["request_id"]]
        assert result.tools_called == old["tools_called"]
        assert result.content == old["content"]
        actual = [(call.function.name, call.function.arguments) for call in result.tool_calls]
        expected = [(call["function"]["name"], call["function"]["arguments"]) for call in old["tool_calls"]]
        assert actual == expected, row["request_id"]
        matched += 1
    else:
        assert not result.tools_called and not result.tool_calls and result.content == raw
        recovered.append(row["request_id"])
assert recovered == ["chatcmpl-a87691b041c07a87"]
assert sum(row["event"] == "parser_nonprogress" for row in events) == 1
proof = {
    "observed_at": datetime.now(UTC).isoformat(), "kernel_version": 9,
    "pinned_parser_source_sha256": helpers["FIXTURE"]["parser_source_sha256"],
    "successful_saved_parser_outputs_unchanged": matched,
    "previously_hung_requests_returned": recovered,
    "newly_rejected_previously_returned_requests": 0,
    "model_generated": False,
    "execution_environment": "local_pinned_official_parser_with_protocol_type_stubs",
    "guard_events": events,
}
(EXP / "artifacts/parser_guard_saved_replay.json").write_text(json.dumps(proof, ensure_ascii=False, indent=2) + "\n")
print(json.dumps({key: value for key, value in proof.items() if key != "guard_events"}, ensure_ascii=False))
