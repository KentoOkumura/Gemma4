"""Count explicit observed mechanisms; overlapping events are not causal partitions."""

import csv
import json
import re
from collections import defaultdict

from summarize_exp001_failures import HERE, ORIGINAL, ROOT, digest, read_csv, read_json

DECLARED_TOOLS = {
    "run_command",
    "read_file",
    "edit_file",
    "write_file",
    "get_status",
    "submit_patch",
    "get_code_neighbors",
    "get_code_subgraph",
    "search_similar_code",
}


def main():
    inventory = read_json(HERE / "failure_operation_inventory.json")
    baseline = read_json(HERE / "exp001_failures.json")
    for relative, expected in baseline["source_sha256"].items():
        assert digest(ROOT / relative) == expected, relative
    assert inventory["source_sha256"]["exp001_failures.json"] == digest(
        HERE / "exp001_failures.json"
    )
    tasks = {r["instance_id"]: r for r in baseline["observations"] if not r["resolved"]}
    originals = {r["instance_id"]: r for r in read_json(ORIGINAL / "task_results.json")}
    groups = defaultdict(list)
    by_task = defaultdict(list)
    test_calls = []
    for c in inventory["calls"]:
        by_task[c["instance_id"]].append(c)
        obs, args, tool = c["observation"], c["arguments"], c["tool"]
        error = obs.get("error_type")
        payload = obs.get("details", obs)
        command = args.get("command", "")
        message = obs.get("error_message", "")
        flags = []
        if tool not in DECLARED_TOOLS:
            flags.append("undeclared_tool_name")
        if "mandatory input parameters are not present" in obs.get("error", ""):
            flags.append("missing_required_edit_argument")
        if tool == "read_file":
            if error == "FileReadError":
                flags.append("read_path_not_found")
                flags.append(
                    "read_path_contains_line_argument"
                    if "start_line:" in args["filepath"]
                    else "read_guessed_path_not_found"
                )
            if error == "ValueError":
                flags.append("read_invalid_line_range")
            if set(args) - {"filepath", "start_line", "end_line"}:
                flags.append("read_misspelled_argument_ignored")
                assert obs["status"] == "ok" and obs["start_line"] == 1
            if obs.get("is_truncated"):
                flags.append("read_truncated")
        if error == "FileEditError":
            flags.append("edit_match_error")
            if "old_string not found" in message:
                flags.append("edit_old_string_not_found")
            elif "Target string occurs" in message:
                flags.append("edit_multiple_matches")
            elif "old_string and new_string are identical" in message:
                flags.append("edit_no_change")
            else:
                raise ValueError(message)
        if error == "BudgetExceeded":
            flags.append("budget_rejection")
            if tool in {"edit_file", "write_file"}:
                flags.append("edit_budget_rejection")
            else:
                flags.append("read_search_budget_rejection")
        if tool == "run_command":
            if error == "TimeoutExceeded":
                flags.append("generation_command_timeout")
            is_grep = bool(re.match(r"^(git\s+)?grep\s", command))
            if is_grep and payload.get("exit_code") == 1 and not payload.get("stdout"):
                stderr = payload.get("stderr", "")
                if not stderr or all("binary file matches" in s for s in stderr.splitlines()):
                    flags.append("grep_no_match_reported_error")
                else:
                    raise ValueError((command, stderr))
            if re.match(r"^(?:pytest\b|python\d?(?:\.\d+)?\s+-m\s+(?:pytest|unittest)\b)", command):
                flags.append("actual_test_runner_request")
                # These concrete invocations were reviewed; errors may be masked by a pipe.
                combined = payload.get("stdout", "") + payload.get("stderr", "")
                if "file or directory not found" in combined:
                    kind = "test_path_missing"
                elif "No module named" in combined and "error during collection" in combined:
                    kind = "test_dependency_collection_error"
                elif payload.get("exit_code") == 5:
                    kind = "test_nothing_selected"
                elif payload.get("exit_code") == 1:
                    kind = "test_failed"
                elif payload.get("exit_code") == 0 and re.search(r"\b\d+ passed\b", combined):
                    kind = "test_command_exit_zero"
                else:
                    raise ValueError((command, obs))
                flags.append(kind)
                test_calls.append(
                    {
                        "instance_id": c["instance_id"],
                        "ordinal": c["ordinal"],
                        "command": command,
                        "kind": kind,
                        "exit_code": payload.get("exit_code"),
                        "output_tail": combined[-600:],
                    }
                )
        for flag in flags:
            groups[flag].append({"instance_id": c["instance_id"], "ordinal": c["ordinal"]})

    for key, calls in by_task.items():
        edits = [c for c in calls if c["tool"] in {"edit_file", "write_file"}]
        if edits and edits[0]["observation"].get("error_type") == "BudgetExceeded":
            groups["first_edit_request_budget_rejected"].append(
                {"instance_id": key, "ordinal": edits[0]["ordinal"]}
            )
    names = {
        "undeclared_tool_name",
        "missing_required_edit_argument",
        "read_path_not_found",
        "read_path_contains_line_argument",
        "read_guessed_path_not_found",
        "read_invalid_line_range",
        "read_misspelled_argument_ignored",
        "read_truncated",
        "edit_match_error",
        "edit_old_string_not_found",
        "edit_multiple_matches",
        "edit_no_change",
        "budget_rejection",
        "edit_budget_rejection",
        "read_search_budget_rejection",
        "generation_command_timeout",
        "grep_no_match_reported_error",
        "actual_test_runner_request",
        "test_path_missing",
        "test_dependency_collection_error",
        "test_nothing_selected",
        "test_failed",
        "test_command_exit_zero",
        "first_edit_request_budget_rejected",
    }
    counts = {}
    for name in sorted(names):
        occurrences = groups[name]
        ids = sorted({c["instance_id"] for c in occurrences})
        counts[name] = {
            "tasks": len(ids),
            "requests": len(occurrences),
            "task_ids": ids,
            "occurrences": occurrences,
        }
    missing = set(counts["missing_required_edit_argument"]["task_ids"])
    tests = set(counts["actual_test_runner_request"]["task_ids"])
    caps = {
        "model_calls_80_reached": [k for k in tasks if originals[k]["total_llm_calls"] >= 80],
        "max_observed_model_calls": max(originals[k]["total_llm_calls"] for k in tasks),
        "missing_argument_and_generation_timeout": [
            k for k in sorted(missing) if tasks[k]["generation_timeout"]
        ],
        "no_actual_test_runner_request": sorted(set(tasks) - tests),
    }
    features = read_csv(ROOT / "studies/exp001_public_error_analysis/task_features.csv")
    path_groups = defaultdict(list)
    for key in tasks:
        f = features[key]
        category = (
            "empty"
            if f["empty_patch"] == "True"
            else (
                "no_reference_source_file"
                if int(f["gold_source_overlap"]) == 0
                else "all_reference_source_files"
                if float(f["gold_source_recall"]) == 1
                else "some_reference_source_files"
            )
        )
        path_groups[category].append(key)
    result = {
        "scope": inventory["cohort"],
        "failed_tasks": len(tasks),
        "recorded_tool_requests": len(inventory["calls"]),
        "source_sha256": {
            str(path.relative_to(ROOT)): digest(path)
            for path in [
                HERE / "failure_operation_inventory.json",
                HERE / "exp001_failures.json",
                ORIGINAL / "task_results.json",
                ROOT / "studies/exp001_public_error_analysis/task_features.csv",
            ]
        },
        "notes": [
            "Task counts overlap and are observations, not exclusive root-cause attribution.",
            "A failed request can be recovered later; it does not itself explain final failure.",
            "Tool outputs were not exhaustively replayed against historical file contents.",
            "Unexpected read keys are observed tool arguments; "
            "model/parser responsibility is not isolated.",
            "Test-runner commands are inspected separately from keyword presence inside scripts.",
        ],
        "counts": counts,
        "limits": caps,
        "test_requests": test_calls,
        "reference_file_overlap": dict(path_groups),
    }
    (HERE / "failure_mechanisms.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    )
    with (HERE / "failure_mechanisms_by_task.csv").open("w", newline="") as stream:
        fields = [
            "instance_id",
            "model_calls",
            "generation_timeout",
            "tool_limit_reached",
            *sorted(names),
        ]
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        for key, row in tasks.items():
            writer.writerow(
                {
                    "instance_id": key,
                    "model_calls": originals[key]["total_llm_calls"],
                    "generation_timeout": row["generation_timeout"],
                    "tool_limit_reached": row["tool_limit_reached"],
                    **{n: sum(c["instance_id"] == key for c in groups[n]) for n in sorted(names)},
                }
            )
    print(
        json.dumps(
            {
                "counts": {
                    k: {a: b for a, b in v.items() if a in {"tasks", "requests"}}
                    for k, v in counts.items()
                },
                "limits": {
                    **caps,
                    "no_actual_test_runner_request": len(caps["no_actual_test_runner_request"]),
                },
                "test_requests": test_calls,
                "reference_file_overlap": {k: len(v) for k, v in path_groups.items()},
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
