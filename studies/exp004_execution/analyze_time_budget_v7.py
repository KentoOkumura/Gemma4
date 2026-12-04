"""Read saved v7 results; estimate truncation exposure without rerunning Gemma."""

import hashlib
import json
import statistics
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp004_budget_control_local_edit"
BASE = EXP / "artifacts/kaggle_inference_v13/artifacts/full_generation_v7/budget_control_local_edit"
SOURCE = BASE / "task_results.json"


def distribution(values):
    values = sorted(values)
    if not values:
        return {"count": 0}
    return {
        "count": len(values),
        "sum": sum(values),
        "mean": statistics.mean(values),
        "median": statistics.median(values),
        "p90": values[min(len(values) - 1, int(len(values) * 0.9))],
        "max": max(values),
    }


def main():
    rows = json.loads(SOURCE.read_text())
    finished = [r for r in rows if r.get("state") == "finished"]
    solved = [r for r in finished if r.get("resolved")]
    overhead = sum(
        r["timing"]["generation_pipeline_seconds"] - r["timing"]["agent_seconds"] for r in finished
    )
    report = {
        "source": str(SOURCE.relative_to(ROOT)),
        "source_sha256": hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
        "denominator": len(rows),
        "finished": len(finished),
        "solved": len(solved),
        "observed_generation_overhead_seconds": overhead,
        "agent_seconds": distribution([r["timing"]["agent_seconds"] for r in finished]),
        "solved_agent_seconds": distribution([r["timing"]["agent_seconds"] for r in solved]),
        "solved_session_timeout_count": sum(
            "session timeout" in (r.get("error_message") or "").lower() for r in solved
        ),
        "caps": [],
        "limitations": [
            "Capping recorded durations is arithmetic only, not a regenerated run "
            "or a prediction of the new score.",
            "A solved task finishing after a cap may already contain a correct patch "
            "before the cap; not verified here.",
            "Time totals exclude common session startup and interrupted-task time. "
            "Hidden task count and timings are unknown.",
        ],
    }
    for cap in (240, 300, 330, 360, 420, 480):
        report["caps"].append(
            {
                "per_task_cap_seconds": cap,
                "clipped_finished_agent_plus_observed_overhead_seconds": sum(
                    min(r["timing"]["agent_seconds"], cap) for r in finished
                )
                + overhead,
                "full_denominator_all_tasks_at_cap_seconds_excluding_overhead": len(rows) * cap,
                "finished_by_cap": sum(r["timing"]["agent_seconds"] <= cap for r in finished),
                "unresolved_finished_by_cap": sum(
                    r["timing"]["agent_seconds"] <= cap and not r.get("resolved") for r in finished
                ),
                "solved_final_state_observed_by_cap": sum(
                    r["timing"]["agent_seconds"] <= cap for r in solved
                ),
                "solved_final_state_observed_after_cap": sum(
                    r["timing"]["agent_seconds"] > cap for r in solved
                ),
            }
        )
    traces = sorted(BASE.glob("tasks/*/agent/attempt_001/traces/trace_*.json"))
    assert len(traces) == len(finished) == 128
    assert {p.stem.removeprefix("trace_") for p in traces} == {r["task_id"] for r in finished}
    counts = Counter()
    completions = []
    solved_completions = []
    tests = []
    body_edit_times = {}
    solved_ids = {r["task_id"] for r in solved}
    raw_counts = Counter()
    raw_thinking_tokens = []
    raw_request_limits = Counter()
    raw_hashes = {}
    trace_hashes = {}
    for path in traces:
        trace = json.loads(path.read_text())
        task_id = path.stem.removeprefix("trace_")
        trace_hashes[str(path.relative_to(ROOT))] = hashlib.sha256(path.read_bytes()).hexdigest()
        for step in trace["steps"]:
            counts[str(step.get("source"))] += 1
            value = step.get("metrics", {}).get("completion_tokens")
            if value is not None:
                completions.append(value)
                if task_id in solved_ids:
                    solved_completions.append(value)
            try:
                observation = step.get("observation", {})
                content = json.loads(observation.get("content", "{}"))
                control = json.loads(content.get("stdout", "{}")).get("budget_control", {})
            except (ValueError, TypeError):
                continue
            if control.get("state", {}).get("body_changed") and task_id not in body_edit_times:
                body_edit_times[task_id] = observation.get("extra", {}).get("elapsed_s")
            if control.get("op") == "test" and "seconds" in control.get("result", {}):
                tests.append(
                    {"task_id": task_id, "resolved": task_id in solved_ids, **control["result"]}
                )
    for path in sorted(BASE.glob("sessions/*/raw_calls/capture-*.jsonl")):
        raw_hashes[str(path.relative_to(ROOT))] = hashlib.sha256(path.read_bytes()).hexdigest()
        with path.open() as handle:
            for line in handle:
                value = json.loads(line)
                raw_counts[value["event"]] += 1
                if value["event"] == "request":
                    request = value["request"]
                    raw_request_limits[
                        (request.get("max_completion_tokens"), request.get("thinking_token_budget"))
                    ] += 1
                if value["event"] == "engine_output" and value.get("finished"):
                    for output in value["outputs"]:
                        ids = output.get("token_ids", [])
                        # Gemma channel delimiters: 100=<|channel>, 101=<channel|>.
                        # Count tokens in the first thought channel, including its header.
                        if (
                            output.get("text", "").startswith("<|channel>thought\n")
                            and ids
                            and ids[0] == 100
                            and 101 in ids
                        ):
                            raw_thinking_tokens.append(ids.index(101) - 1)
    report["trace_step_sources"] = dict(counts)
    report["trace_sha256"] = trace_hashes
    report["trace_completion_tokens"] = distribution(completions)
    report["solved_trace_completion_tokens"] = distribution(solved_completions)
    report["completion_count_above_caps"] = {
        str(cap): {
            "all": sum(v > cap for v in completions),
            "solved": sum(v > cap for v in solved_completions),
        }
        for cap in (1024, 2048, 4096)
    }
    report["completion_excess_above_caps"] = {
        str(cap): sum(max(0, v - cap) for v in completions) for cap in (1024, 2048, 4096)
    }
    report["recorded_targeted_test_seconds"] = distribution([r["seconds"] for r in tests])
    report["recorded_targeted_tests_over_60_seconds"] = [
        {k: v for k, v in r.items() if k != "output"} for r in tests if r["seconds"] > 60
    ]
    report["solved_first_source_change_seconds"] = distribution(
        [v for k, v in body_edit_times.items() if k in solved_ids and v is not None]
    )
    report["solved_source_change_by_cap_counts"] = {
        str(cap): sum(
            v <= cap for k, v in body_edit_times.items() if k in solved_ids and v is not None
        )
        for cap in (180, 240, 300, 360)
    }
    report["raw_events"] = dict(raw_counts)
    report["raw_sha256"] = raw_hashes
    report["raw_request_limits"] = [
        {"max_completion_tokens": k[0], "thinking_token_budget": k[1], "count": v}
        for k, v in raw_request_limits.items()
    ]
    report["resumed_11_task_thought_channel_tokens_including_header"] = distribution(
        raw_thinking_tokens
    )
    report["resumed_11_task_thought_channel_count_above_caps"] = {
        str(cap): sum(v > cap for v in raw_thinking_tokens) for cap in (1024, 2048, 4096)
    }
    report["limitations"].extend(
        [
            "Trace token statistics cover recorded responses only; cancelled in-flight "
            "generations and possible compaction calls are not included.",
            "The raw thought-channel counts cover the resumed 11 tasks only and include "
            "the small channel header, not an exact tokenizer-based thought-only measure.",
            "The first source change may differ from the finally successful patch; "
            "its correctness at each proposed cutoff was not tested.",
        ]
    )
    report["proposed_settings_not_implemented"] = {
        "max_time_minutes": 5,
        "max_output_tokens": 4096,
        "thinking_budget": 2048,
        "command_timeout_seconds": 60,
        "unchanged": {
            "max_tool_calls": 28,
            "max_turns": 80,
            "early_search_stop": 12,
            "search_stop": 20,
        },
        "status": "proposal_only_not_approved_or_executed",
    }
    dest = EXP / "artifacts/submission_v2/public_budget_options_v7.json"
    dest.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(
        json.dumps(
            {k: v for k, v in report.items() if k not in ("trace_sha256", "raw_sha256", "caps")},
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
