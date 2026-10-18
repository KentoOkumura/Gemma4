"""Verify saved evidence and collect workflow annotations; never execute task code."""

import csv
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
ANALYSIS = ROOT / "studies/exp001_public_error_analysis"
ORIGINAL = ROOT / "experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts"
RESCORED = ROOT / "experiments/exp001_budget_fit_baseline/artifacts/kaggle_rescore_v1/artifacts"


def read_json(path):
    return json.loads(path.read_text())


def read_csv(path):
    with path.open(newline="") as stream:
        return {row["instance_id"]: row for row in csv.DictReader(stream)}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    summary = read_json(ANALYSIS / "summary.json")
    files = [ORIGINAL / "task_results.json", RESCORED / "rescoring_task_results.json"]
    for path in files:
        assert digest(path) == summary["source_sha256"][str(path.relative_to(ROOT))]
    original, rescored = [{row["instance_id"]: row for row in read_json(path)} for path in files]
    features = read_csv(ANALYSIS / "task_features.csv")
    causes = read_csv(ANALYSIS / "failure_causes.csv")
    assert len(original) == 129
    assert set(original) == set(rescored) == set(features)
    failures = {key for key, row in rescored.items() if not row["resolved"]}
    assert failures == set(causes)
    observations = []
    for key, before in original.items():
        after = rescored[key]
        assert before["agent_patch"] == after["agent_patch"]
        assert after["resolved"] == (features[key]["resolved"] == "True")
        task_hash = hashlib.sha256(key.encode()).hexdigest()[:24]
        trace_path = ORIGINAL / f"tasks/{task_hash}/agent/attempt_001/traces/trace_{key}.json"
        calls = []
        denied_edit = False
        for step in read_json(trace_path)["steps"]:
            content = step.get("observation", {}).get("content", "")
            try:
                observation = json.loads(content)
            except (ValueError, TypeError):
                observation = {}
            if not isinstance(observation, dict):
                observation = {}
            for call in step.get("tool_calls", []):
                calls.append(call)
                if call["function_name"] in {"edit_file", "write_file"}:
                    denied_edit |= observation.get("error_type") == "BudgetExceeded"
        test_requests = sum(
            call["function_name"] == "run_command"
            and bool(
                re.search(r"pytest|unittest", str(call.get("arguments", {}).get("command", "")))
            )
            for call in calls
        )
        assert test_requests == int(features[key]["test_command_calls"])
        row = {
            "instance_id": key,
            "resolved": after["resolved"],
            "empty_patch": not after["agent_patch"].strip(),
            "repro_or_dummy_only": causes.get(key, {}).get("repro_or_dummy_only") == "True",
            "tool_limit_reached": before["tool_calls"] >= 28,
            "generation_timeout": before["outcome"] == "timeout",
            "edit_rejected_due_to_budget": denied_edit,
            "test_command_requests": test_requests,
            "test_exit_code": after["test_exit_code"],
            "submit_patch_requests": sum(c["function_name"] == "submit_patch" for c in calls),
            "trace_path": str(trace_path.relative_to(ROOT)),
            "trace_sha256": digest(trace_path),
        }
        if key in causes:
            assert denied_edit == (causes[key]["edit_rejected_due_to_budget"] == "True")
        observations.append(row)
    failed = [row for row in observations if not row["resolved"]]
    ids = {
        name: [row["instance_id"] for row in failed if row[name]]
        for name in (
            "empty_patch",
            "repro_or_dummy_only",
            "tool_limit_reached",
            "generation_timeout",
            "edit_rejected_due_to_budget",
            "test_command_requests",
        )
    }
    assert not set(ids["empty_patch"]) & set(ids["repro_or_dummy_only"])
    example_ids = [
        "fastapi_15280",
        "rich_4079",
        "requests_6629",
        "fastapi_14099",
        "fastapi_14371",
        "fastapi_14479",
        "rich_3480",
        "rich_3772",
    ]
    examples = {}
    for key in example_ids:
        row = causes[key]
        examples[key] = {
            field: row[field] for field in ("cause", "trace_path", "patch_path", "test_output_path")
        }
        for field in ("trace_path", "patch_path", "test_output_path"):
            path = ROOT / row[field]
            assert path.is_file()
            examples[key][field + "_sha256"] = digest(path)
    counts = {
        "total": len(observations),
        "passed": sum(row["resolved"] for row in observations),
        "failed": len(failed),
        "original_passed": sum(row["resolved"] for row in original.values()),
        **{name: len(group) for name, group in ids.items()},
        "empty_budget_rejected": sum(
            row["empty_patch"] and row["edit_rejected_due_to_budget"] for row in failed
        ),
        "empty_generation_timeout": sum(
            row["empty_patch"] and row["generation_timeout"] for row in failed
        ),
        "no_test_command_request": sum(not row["test_command_requests"] for row in failed),
        "failed_exit_codes": dict(sorted(Counter(row["test_exit_code"] for row in failed).items())),
        "total_test_command_requests": sum(row["test_command_requests"] for row in observations),
        "total_tasks_with_test_command_request": sum(
            bool(row["test_command_requests"]) for row in observations
        ),
    }
    result = {
        "scope": (
            "Original v2 generation; unchanged 129 patches rescored "
            "in repaired environment (rescore v1)."
        ),
        "notes": [
            "Workflow observations overlap; they are not an exclusive partition of causes.",
            "pytest/unittest string presence counts tool requests, "
            "not successful test execution or all forms of verification.",
            "Generation timeout and grading test timeout are different measurements.",
            "Official hidden-task performance and repaired-environment new generation "
            "were not measured here.",
        ],
        "source_sha256": {
            str(path.relative_to(ROOT)): digest(path)
            for path in files + [ANALYSIS / "failure_causes.csv", ANALYSIS / "task_features.csv"]
        },
        "counts": counts,
        "failed_task_ids": ids,
        "examples": examples,
        "observations": observations,
    }
    (HERE / "exp001_failures.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    )
    print(json.dumps(counts, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
