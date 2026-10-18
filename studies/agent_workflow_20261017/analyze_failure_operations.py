"""Inspect saved tool calls without executing commands or model-generated code."""

import argparse
import json
from collections import Counter, defaultdict

from summarize_exp001_failures import HERE, ORIGINAL, ROOT, digest, read_json


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--review", action="store_true")
    parser.add_argument("--task")
    args = parser.parse_args()
    baseline = read_json(HERE / "exp001_failures.json")
    groups = defaultdict(list)
    calls = []
    schemas = Counter()
    for row in baseline["observations"]:
        if row["resolved"]:
            continue
        path = ROOT / row["trace_path"]
        assert digest(path) == row["trace_sha256"]
        ordinal = 0
        for step in read_json(path)["steps"]:
            step_calls = step.get("tool_calls", [])
            assert len(step_calls) <= 1, "Observation association needs review"
            raw = step.get("observation", {}).get("content", "")
            try:
                observation = json.loads(raw)
            except (ValueError, TypeError):
                observation = {"unparsed": raw}
            for call in step_calls:
                ordinal += 1
                item = {
                    "instance_id": row["instance_id"],
                    "ordinal": ordinal,
                    "step_id": step["step_id"],
                    "tool": call["function_name"],
                    "arguments": call.get("arguments", {}),
                    "observation": observation,
                }
                calls.append(item)
                schemas[tuple(sorted(observation))] += 1
                if (
                    observation.get("status") == "error"
                    or observation.get("error_type")
                    or observation.get("error")
                    or observation.get("unparsed")
                ):
                    groups[(item["tool"], observation.get("error_type", "unknown"))].append(item)
    output = {
        "source_sha256": {"exp001_failures.json": digest(HERE / "exp001_failures.json")},
        "cohort": "75 failed public tasks, original v2 traces and unchanged rescore v1 patches",
        "calls": calls,
        "error_groups": [
            {
                "tool": key[0],
                "error_type": key[1],
                "calls": len(items),
                "tasks": len({item["instance_id"] for item in items}),
                "task_ids": sorted({item["instance_id"] for item in items}),
                "examples": items[:3],
            }
            for key, items in sorted(groups.items())
        ],
    }
    (HERE / "failure_operation_inventory.json").write_text(
        json.dumps(output, ensure_ascii=False, indent=2) + "\n"
    )
    if args.review:
        for c in calls:
            obs = c["observation"]
            if c["tool"] == "run_command":
                detail = obs.get("details", obs)
                if obs.get("status") != "error" and not detail.get("stderr"):
                    continue
                if not detail.get("stdout") and not detail.get("stderr"):
                    continue
                print(
                    json.dumps(
                        {
                            "id": c["instance_id"],
                            "n": c["ordinal"],
                            "command": c["arguments"].get("command"),
                            "exit": detail.get("exit_code"),
                            "stdout": detail.get("stdout", "")[-300:],
                            "stderr": detail.get("stderr", "")[-500:],
                        },
                        ensure_ascii=False,
                    )
                )
        print("MISSING_ARGUMENTS")
        missing = defaultdict(list)
        for c in calls:
            if "error" in c["observation"]:
                missing[c["instance_id"]].append(c)
            if "unparsed" in c["observation"]:
                print("UNPARSED", c)
        for key, items in missing.items():
            print(key, len(items), [c["ordinal"] for c in items])
        print("READ_ERRORS")
        for c in calls:
            if c["tool"] == "read_file" and c["observation"].get("error_type") not in {
                None,
                "BudgetExceeded",
            }:
                print(
                    c["instance_id"],
                    c["ordinal"],
                    c["arguments"],
                    c["observation"].get("error_message"),
                )
        print("UNEXPECTED_READ_ARGUMENTS")
        for c in calls:
            if c["tool"] == "read_file" and set(c["arguments"]) - {
                "filepath",
                "start_line",
                "end_line",
            }:
                print(
                    c["instance_id"],
                    c["ordinal"],
                    c["arguments"],
                    {k: v for k, v in c["observation"].items() if k != "content"},
                )
        return
    if args.task:
        orig = next(
            r for r in read_json(ORIGINAL / "task_results.json") if r["instance_id"] == args.task
        )
        print(
            json.dumps(
                {
                    k: v
                    for k, v in orig.items()
                    if k not in {"test_output", "agent_patch", "test_results"}
                },
                ensure_ascii=False,
            )[:3000]
        )
        for c in calls:
            if c["instance_id"] != args.task:
                continue
            obs = c["observation"]
            payload = obs.get("details", obs)
            print(
                json.dumps(
                    {
                        "n": c["ordinal"],
                        "step": c["step_id"],
                        "tool": c["tool"],
                        "args": c["arguments"]
                        if c["tool"] in {"run_command", "read_file"}
                        else {k: str(v)[:120] for k, v in c["arguments"].items()},
                        "result": obs.get("error_type")
                        or obs.get("error")
                        or obs.get("status")
                        or "no observation",
                        "lines": [obs.get(k) for k in ["start_line", "end_line", "total_lines"]],
                        "truncated": obs.get("is_truncated"),
                        "exit": payload.get("exit_code"),
                        "stderr": payload.get("stderr", "")[:300],
                    },
                    ensure_ascii=False,
                )
            )
        return
    print(
        json.dumps(
            {
                "tool_counts": Counter(c["tool"] for c in calls),
                "schemas": [{"keys": k, "n": n} for k, n in schemas.items()],
                "errors": [
                    {
                        **{k: v for k, v in g.items() if k not in {"examples", "task_ids"}},
                        "examples": [
                            {
                                "id": c["instance_id"],
                                "ordinal": c["ordinal"],
                                "arguments": str(c["arguments"])[:150],
                                "response": str(c["observation"])[:500],
                            }
                            for c in g["examples"]
                        ],
                    }
                    for g in output["error_groups"]
                ],
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
