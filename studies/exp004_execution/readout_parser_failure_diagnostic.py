"""Audit the four-task diagnostic using pinned outputs, raw parser calls and traces."""

import hashlib
import json
import runpy
import sys
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
ID = "parser_failure_tasks_text_request_v1"
BASE = EXP / "artifacts/kaggle_inference_v11"
OUTPUT = BASE / "artifacts/diagnostics" / ID


def read(path):
    return json.loads(path.read_text())


def sha(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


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


def main():
    audit = read(BASE / "download_audit.json")
    for name, digest in audit["files_sha256"].items():
        assert sha(BASE / name) == digest, name
    seal = read(OUTPUT / "checkpoint_sha256.json")
    for name, digest in seal.items():
        if "/agent/attempt_001/" in name:
            assert sha(OUTPUT / name) == digest, name
    manifest = read(OUTPUT / "manifest.json")
    assert manifest["contract"]["parser_progress_guard"]["enabled"] is False
    accepted = read(EXP / "metrics.json")["evidence"]["text_request_revision"]
    assert manifest["contract"]["agent_file_sha256"] == accepted["file_sha256"]
    results = read(OUTPUT / "task_results.json")
    assert [r["instance_id"] for r in results] == audit["selected_task_ids"]
    session = OUTPUT / "sessions" / audit["session"]
    raw_dir = session / "raw_calls"
    records = []
    for path in raw_dir.glob("capture-*.jsonl"):
        with path.open() as handle:
            records.extend(json.loads(line) for line in handle)
    records.sort(key=lambda row: row["recorded_at"])
    counts = Counter(row["event"] for row in records)
    assert counts["parser_progress_guard_installed"] == counts["parser_nonprogress"] == 0
    by_request = defaultdict(list)
    for row in records:
        if row["request_id"]:
            by_request[row["request_id"]].append(row)
    support = runpy.run_path(str(EXP / "tests/test_parser_progress_guard.py"))
    parser = support["load_official_parser"]().Gemma4ToolParser(object())
    capture_config = read(raw_dir / "capture_config.json")
    assert capture_config["server_failure_capture"]["parser_progress_guard"]["enabled"] is False
    parser_config = capture_config["raw_call_diagnostic"]
    assert (
        sha(EXP / "assets/vllm_gemma4_tool_parser_v0.19.1.py.txt")
        == parser_config["vllm_source_sha256"]["parser"]
    )
    http_calls, request_rows, replays = [], [], []
    for request_id, rows in by_request.items():
        requests = [row for row in rows if row["event"] == "request"]
        assert len(requests) == 1 and requests[0]["mode"] == "full"
        inputs = [row for row in rows if row["event"] == "parser_input"]
        outputs = [row for row in rows if row["event"] == "parser_output"]
        responses = [row for row in rows if row["event"] == "response"]
        engine_texts = [
            out["text"] for row in rows if row["event"] == "engine_output" for out in row["outputs"]
        ]
        parsed = []
        for before, after in zip(inputs, outputs, strict=True):
            raw = before["inputs"]["model_output"]
            assert before["method"] == after["method"] == "extract_tool_calls"
            assert any(raw in text for text in engine_texts)
            array_calls = []

            def profile(frame, event, arg, array_calls=array_calls):
                if event == "call" and frame.f_code.co_name == "_parse_gemma4_array":
                    array_calls.append(frame.f_locals.get("arr_str"))

            previous = sys.getprofile()
            try:
                sys.setprofile(profile)
                with support["bounded_lines"](limit=1000000):
                    replayed = parser.extract_tool_calls(raw, {})
            finally:
                sys.setprofile(previous)
            actual = [
                {"name": c["function"]["name"], "arguments": json.loads(c["function"]["arguments"])}
                for c in after["result"]["tool_calls"]
            ]
            replay_calls = [
                {"name": c.function.name, "arguments": json.loads(c.function.arguments)}
                for c in replayed.tool_calls
            ]
            assert replay_calls == actual, request_id
            parsed.extend(actual)
            replays.append(
                {
                    "request_id": request_id,
                    "tool_calls": len(actual),
                    "array_parser_calls": len(array_calls),
                    "exact_match": True,
                    "seconds": (
                        datetime.fromisoformat(after["recorded_at"])
                        - datetime.fromisoformat(before["recorded_at"])
                    ).total_seconds(),
                    "unparsed_tool_marker": "<|tool_call>" in raw and not actual,
                }
            )
        response_calls = []
        for response in responses:
            for choice in response["response"].get("choices", []):
                for call in choice["message"].get("tool_calls") or []:
                    value = {
                        "name": call["function"]["name"],
                        "arguments": json.loads(call["function"]["arguments"]),
                    }
                    response_calls.append(value)
                    http_calls.append(
                        {
                            **value,
                            "request_id": request_id,
                            "http_tool_call_id": call["id"],
                            "request_at": requests[0]["recorded_at"],
                        }
                    )
        assert parsed == response_calls, request_id
        request_rows.append(
            {
                "request_id": request_id,
                "recorded_at": requests[0]["recorded_at"],
                "parser_inputs": len(inputs),
                "parser_outputs": len(outputs),
                "responses": len(responses),
                "request_errors": [
                    row["error_type"] for row in rows if row["event"] == "request_error"
                ],
            }
        )
    trace_calls, task_rows, failures = [], [], []
    for result in results:
        instance_id = result["instance_id"]
        directory = (
            OUTPUT
            / "tasks"
            / hashlib.sha256(instance_id.encode()).hexdigest()[:24]
            / "agent/attempt_001"
        )
        trace = read(directory / "traces" / f"trace_{instance_id}.json")
        assert result == read(directory / "result.json")
        start = read(directory / "started.json")
        assert start["attempt"] == 1 and result["state"] == "finished"
        formats, observations, controllers = Counter(), [], {}
        task_requests = [
            row
            for row in request_rows
            if start["started_at"] <= row["recorded_at"] <= result["finished_at"]
        ]
        for step in trace["steps"]:
            observation = unpack(step.get("observation", {}))
            for value in dictionaries(observation):
                control = value.get("budget_control")
                if isinstance(control, dict) and isinstance(control.get("operation"), int):
                    controllers[control["operation"]] = control
            for call in step.get("tool_calls", []):
                trace_calls.append(
                    {
                        "name": call["function_name"],
                        "arguments": call["arguments"],
                        "instance_id": instance_id,
                        "step_id": step["step_id"],
                    }
                )
                if call["function_name"] != "run_skill_script":
                    continue
                args = call["arguments"].get("args")
                text_request = (
                    isinstance(args, dict)
                    and set(args) == {"request"}
                    and isinstance(args["request"], str)
                )
                form = (
                    "text_request"
                    if text_request
                    else "array"
                    if isinstance(args, list)
                    else "other"
                )
                formats[form] += 1
                errors = [
                    value
                    for value in dictionaries(observation)
                    if value.get("error") or value.get("error_code") or value.get("error_type")
                ]
                if errors:
                    item = {
                        "instance_id": instance_id,
                        "step_id": step["step_id"],
                        "arguments": call["arguments"],
                        "errors": errors,
                    }
                    observations.append(item)
                    failures.append(item)
        controls = [controllers[key] for key in sorted(controllers)]
        edits = [r for r in controls if r.get("op") == "edit"]
        official_budget_rejections = [
            item
            for item in observations
            if any(error.get("error_type") == "BudgetExceeded" for error in item["errors"])
        ]
        before_execution = result["control_evidence"]["pre_execution_script_errors"]
        request_count_reconciled = sum(formats.values()) == result["control_evidence"][
            "internal_operations"
        ] + sum(before_execution.values()) + len(official_budget_rejections)
        assert request_count_reconciled
        task_rows.append(
            {
                "instance_id": instance_id,
                "resolved": result["resolved"],
                "outcome": result["outcome"],
                "error_message": result.get("error_message"),
                "timing": result["timing"],
                "model_requests": len(task_requests),
                "incomplete_requests": [
                    r for r in task_requests if not r["responses"] and not r["request_errors"]
                ],
                "script_argument_formats": dict(formats),
                "edit_operations": len(edits),
                "successful_edits": sum(r["status"] == "ok" for r in edits),
                "first_body_edit_operation": result["control_evidence"][
                    "first_body_edit_operation"
                ],
                "pre_execution_errors": result["control_evidence"]["pre_execution_script_errors"],
                "official_budget_rejected_requests": len(official_budget_rejections),
                "request_count_reconciled_in_readout": request_count_reconciled,
                "request_decode_rejections": sum(
                    r.get("op") is None for r in controls if r["status"] == "rejected"
                ),
                "rejected_operations": [
                    {key: r.get(key) for key in ("operation", "op", "error")}
                    for r in controls
                    if r["status"] == "rejected"
                ],
                "official_budgeted_calls": result["control_evidence"]["official_budgeted_calls"],
                "internal_operations": result["control_evidence"]["internal_operations"],
                "counting_differences": result["control_evidence"]["counting_differences"],
                "script_errors": observations,
            }
        )
    assert len(http_calls) == len(trace_calls), (len(http_calls), len(trace_calls))
    for http, trace in zip(http_calls, trace_calls, strict=True):
        assert all(http[key] == trace[key] for key in ("name", "arguments")), (http, trace)
    remote_metrics = read(OUTPUT / "metrics.json")
    proof = remote_metrics["evidence"]["diagnostics"][ID]
    assert proof["execution_finished"] and proof["all_first_attempts_finished"]
    summary = read(OUTPUT / "summary.json")
    assert summary["denominator"] == len(results)
    assert summary["resolved"] == sum(row["resolved"] for row in results)
    assert summary["states"] == dict(Counter(row["state"] for row in results))
    report = {
        "observed_at": datetime.now(UTC).isoformat(),
        "kernel_version": 11,
        "performance_result": False,
        "summary": summary,
        "finished_at": read(session / "finished.json")["finished_at"],
        "session_main_pipeline_elapsed_seconds": proof["notebook_runtime_seconds"],
        "notebook_runtime_seconds": None,
        "events": dict(counts),
        "model_requests": len(request_rows),
        "parser_replays": replays,
        "parser_replays_matched": len(replays),
        "array_parser_calls": sum(row["array_parser_calls"] for row in replays),
        "max_parser_seconds": max(row["seconds"] for row in replays),
        "unparsed_tool_marker_responses": sum(row["unparsed_tool_marker"] for row in replays),
        "http_trace_calls_matched": len(http_calls),
        "script_requests": sum(sum(row["script_argument_formats"].values()) for row in task_rows),
        "text_request_calls": sum(
            row["script_argument_formats"].get("text_request", 0) for row in task_rows
        ),
        "pre_execution_argument_errors": sum(
            row["pre_execution_errors"].get("INVALID_ARGUMENTS", 0) for row in task_rows
        ),
        "request_decode_rejections": sum(row["request_decode_rejections"] for row in task_rows),
        "official_budget_rejected_requests": sum(
            row["official_budget_rejected_requests"] for row in task_rows
        ),
        "request_counts_reconciled_in_readout": all(
            row["request_count_reconciled_in_readout"] for row in task_rows
        ),
        "incomplete_requests": [
            row for row in request_rows if not row["responses"] and not row["request_errors"]
        ],
        "parser_progress_guard_enabled": False,
        "accepted_agent_files_identical": True,
        "official_compile": read(OUTPUT / "official_compile.json"),
        "gpus": manifest["contract"]["gpus"],
        "task_results": task_rows,
        "request_summaries": request_rows,
        "download_audit": str((BASE / "download_audit.json").relative_to(EXP)),
        "source_sha256": manifest["contract"]["source_sha256"],
    }
    target = EXP / "artifacts/parser_failure_text_v1_readout.json"
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(
        json.dumps(
            {
                key: value
                for key, value in report.items()
                if key
                not in {"parser_replays", "request_summaries", "official_compile", "task_results"}
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    for row in task_rows:
        print(
            json.dumps(
                {key: value for key, value in row.items() if key != "script_errors"},
                ensure_ascii=False,
            )
        )


if __name__ == "__main__":
    main()
