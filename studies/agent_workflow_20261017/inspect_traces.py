"""Count tool requests in saved first-attempt traces without reading model reasoning."""

import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GRAPH_TOOLS = {"search_similar_code", "get_code_neighbors", "get_code_subgraph"}
SOURCES = {
    "exp001_kaggle_v2": "experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts",
    "exp004_control_v2": (
        "experiments/exp004_budget_control_local_edit/artifacts/"
        "kaggle_control_v2/artifacts/budget_fit"
    ),
    "exp004_candidate_v2": (
        "experiments/exp004_budget_control_local_edit/artifacts/"
        "kaggle_inference_v2/artifacts/budget_control_local_edit"
    ),
}


def inspect(relative):
    paths = sorted((ROOT / relative).glob("tasks/*/agent/attempt_001/traces/trace_*.json"))
    if not paths:
        raise FileNotFoundError(relative)
    requests = Counter()
    graph_tasks = []
    graph_descriptions = 0
    calls_per_step = Counter()
    multi_call_examples = []
    for path in paths:
        trace = json.loads(path.read_text())
        for step in trace.get("steps", []):
            calls = step.get("tool_calls", [])
            if not calls:
                continue
            calls_per_step[len(calls)] += 1
            if len(calls) > 1 and len(multi_call_examples) < 3:
                multi_call_examples.append(
                    {
                        "trace": str(path.relative_to(ROOT)),
                        "step_id": step.get("step_id"),
                        "llm_call_count": step.get("llm_call_count"),
                        "tools": [call["function_name"] for call in calls],
                    }
                )
        counts = Counter(
            call["function_name"]
            for step in trace.get("steps", [])
            for call in step.get("tool_calls", [])
        )
        requests.update(counts)
        if any(counts[name] for name in GRAPH_TOOLS):
            graph_tasks.append(
                {
                    "trace": str(path.relative_to(ROOT)),
                    "counts": {name: counts[name] for name in sorted(GRAPH_TOOLS)},
                }
            )
        graph_descriptions += any(
            step.get("extra", {}).get("event_type") == "task_prompt"
            and "## Code Intelligence Tools" in step.get("message", "")
            for step in trace.get("steps", [])
        )
    return {
        "source": relative,
        "trace_count": len(paths),
        "tool_requests": dict(sorted(requests.items())),
        "graph_tool_requests": {name: requests[name] for name in sorted(GRAPH_TOOLS)},
        "task_prompts_with_graph_tools_description": graph_descriptions,
        "graph_tool_tasks": graph_tasks,
        "tool_calls_per_recorded_step": dict(sorted(calls_per_step.items())),
        "multi_call_examples": multi_call_examples,
    }


if __name__ == "__main__":
    result = {name: inspect(relative) for name, relative in SOURCES.items()}
    output = Path(__file__).with_name("trace_usage.json")
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))
