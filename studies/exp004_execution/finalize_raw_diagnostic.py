"""Record the bounded conclusion from the completed v4 raw-output diagnosis."""

import json
from datetime import UTC, datetime
from pathlib import Path

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
analysis = json.loads((EXP / "artifacts/raw_diagnostic_v1_analysis.json").read_text())
old = json.loads((EXP / "artifacts/kaggle_inference_v3/artifacts/budget_control_local_edit/manifest.json").read_text())["contract"]
new = json.loads((EXP / "artifacts/kaggle_inference_v4/artifacts/diagnostics/requests_7505_raw_v1/manifest.json").read_text())["contract"]
checked = ("agent_file_sha256", "model", "inputs", "wheelhouse", "official_versions", "installed_versions", "python", "gpus")
for key in checked:
    assert old[key] == new[key], key
bad = [call for call in analysis["calls"] if call["pre_execution_errors"]]
assert [call["trace_step_id"] for call in bad] == [8, 15, 24, 33]
assert analysis["http_trace_calls_matched"] == 34
assert len(analysis["parser_replays"]) == 35
assert analysis["model_requests"] == 37
path = EXP / "metrics.json"
metrics = json.loads(path.read_text())
proof = metrics["evidence"]["diagnostics"]["requests_7505_raw_v1"]
assert metrics["evidence"]["execution_runs"]["inference_v4_diagnostic"]["execution_finished_normally"]
proof.update(
    report="../../docs/surveys/exp004-raw-call-diagnostic_20261020.md",
    analysis_finished_at=datetime.now(UTC).isoformat(),
    capture_records=analysis["capture_records"],
    raw_capture_requests_with_engine_and_response=37,
    failed_trace_steps=[8, 15, 24, 33],
    raw_format_errors={"missing_string_delimiter": 1, "literal_japanese_brackets": 2, "nested_required_keys": 1},
    model_output_already_malformed=True,
    valid_input_corrupted_by_parser_observed=False,
    root_cause_scope="Four reproduced pre-execution errors in v4 requests_7505 only",
    v3_unchanged_manifest_fields=list(checked),
    local_test_count=61,
    additional_repetition_started=False,
)
metrics["evidence"]["call_interface_repair"].update(
    additional_model_run_started=True,
    raw_diagnostic="evidence.diagnostics.requests_7505_raw_v1",
    model_vs_parser_root_cause_confirmed=True,
    root_cause_scope="Four reproduced pre-execution errors in v4 requests_7505 only; v3 raw text remains unavailable",
)
path.write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n")
print(json.dumps({"unchanged_v3_manifest_fields": list(checked), "diagnosis_recorded": True}))
