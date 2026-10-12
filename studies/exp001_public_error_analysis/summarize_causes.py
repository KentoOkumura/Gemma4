"""Join reviewed explanations to complete, hashed task evidence."""

import csv
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
cases = json.loads((HERE / "cases.json").read_text())
with (HERE / "cause_notes.tsv").open() as stream:
    notes = list(csv.DictReader(stream, delimiter="\t"))
assert len(notes) == len({r["instance_id"] for r in notes}) == 75
by_id = {r["instance_id"]: r["cause"] for r in notes}
assert set(by_id) == {c["instance_id"] for c in cases if not c["resolved"]}

repro_only_ids = {
    "rich_4075",
    "fastapi_14258",
    "fastapi_14873",
    "fastapi_13207",
    "rich_3882",
    "requests_6757",
    "requests_6629",
    "rich_3469",
}
failures, all_diagnostics = [], []
groups = defaultdict(list)
for case in cases:
    actual_edits = [
        a
        for a in case["calls"]
        if a["name"] in ("edit_file", "write_file")
        and isinstance(a["observation"], dict)
        and a["observation"].get("status") == "ok"
    ]
    denied_edits = [
        a
        for a in case["calls"]
        if a["name"] in ("edit_file", "write_file")
        and isinstance(a["observation"], dict)
        and a["observation"].get("error_type") == "BudgetExceeded"
    ]
    failed_edits = [
        a
        for a in case["calls"]
        if a["name"] in ("edit_file", "write_file")
        and isinstance(a["observation"], dict)
        and a["observation"].get("status") == "error"
    ]
    lines = [line.strip() for line in case["problem_statement"].splitlines() if line.strip()]
    body = " ".join(lines[1:])
    body = re.sub(r"https?://\S+|#\d+|\b(?:fixes|fix|closes|close)\b", "", body, flags=re.I)
    title_refs_only = not body.strip(" .,;:-_\r\n")
    diagnostic = {
        "instance_id": case["instance_id"],
        "repo": case["repo"],
        "resolved": case["resolved"],
        "title_and_references_only": title_refs_only,
        "contains_url": bool(re.search(r"https?://", case["problem_statement"])),
        "code_fence_in_problem": "```" in case["problem_statement"],
        "edit_rejected_due_to_budget": bool(denied_edits),
        "failed_edit_calls": len(failed_edits),
        "first_successful_edit_ordinal": actual_edits[0]["ordinal"] if actual_edits else None,
        "repro_or_dummy_only": case["instance_id"] in repro_only_ids,
    }
    all_diagnostics.append(diagnostic)
    for name in (
        "title_and_references_only",
        "contains_url",
        "code_fence_in_problem",
        "edit_rejected_due_to_budget",
    ):
        groups[(name, diagnostic[name])].append(case)
    if case["resolved"]:
        continue
    failures.append(
        {
            **diagnostic,
            "cause": by_id[case["instance_id"]],
            "generation_outcome": case["generation_outcome"],
            "tool_calls": case["tool_calls"],
            "test_exit_code": case["test_exit_code"],
            "empty_patch": case["empty_patch"],
            "gold_source_paths": "|".join(case["gold"]["source_paths"]),
            "agent_paths": "|".join(case["agent"]["paths"]),
            "failed_nodes": "|".join(dict.fromkeys(i["node"] for i in case["issues"])),
            "test_output_path": case["rescored_directory"] + "/test_output.txt",
            "patch_path": case["rescored_directory"] + "/agent.patch",
            "trace_path": case["original_directory"]
            + "/traces/trace_"
            + case["instance_id"]
            + ".json",
        }
    )
assert len(failures) == 75
assert all(c["gold_files"] >= 1 for c in cases), "Both unified and git diff formats required"
for filename, rows in (
    ("failure_causes.csv", failures),
    ("trace_diagnostics.csv", all_diagnostics),
):
    with (HERE / filename).open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
tables = [
    {
        "feature": key[0],
        "value": key[1],
        "n": len(rows),
        "resolved": sum(c["resolved"] for c in rows),
    }
    for key, rows in groups.items()
]
for repo in sorted({c["repo"] for c in cases}):
    for name, predicate in (
        ("problem<=200", lambda c: c["problem_chars"] <= 200),
        ("gold_lines<=20", lambda c: c["gold_changed_lines"] <= 20),
    ):
        for value in (False, True):
            rows = [c for c in cases if c["repo"] == repo and predicate(c) == value]
            tables.append(
                {
                    "repo": repo,
                    "feature": name,
                    "value": value,
                    "n": len(rows),
                    "resolved": sum(c["resolved"] for c in rows),
                }
            )
supplement = {
    "tables": tables,
    "empty_failed_ids": [c["instance_id"] for c in cases if not c["resolved"] and c["empty_patch"]],
    "repro_or_dummy_only_failed_ids": sorted(repro_only_ids),
    "failure_exit_counts": dict(
        Counter(str(c["test_exit_code"]) for c in cases if not c["resolved"])
    ),
    "all_75_have_reviewed_cause": True,
}
(HERE / "diagnostics.json").write_text(json.dumps(supplement, ensure_ascii=False, indent=2) + "\n")
print(json.dumps(supplement, ensure_ascii=False, indent=2))
