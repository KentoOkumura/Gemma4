"""Reproducible public-task EDA and saved exp001 trajectory diagnostics.

Run from the repository root with uv run python and the repository cache settings.
No model calls, code execution from task data, or evaluation changes are made.
"""

from __future__ import annotations

import csv
import hashlib
import json
import re
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
ART = ROOT / "experiments/exp001_budget_fit_baseline/artifacts"
OLD = ART / "kaggle_v2/artifacts"
NEW = ART / "kaggle_rescore_v1/artifacts"
AUDIT = ART / "kaggle_audit_v7/artifacts"


def load(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(name, value):
    (HERE / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def patch_info(text):
    paths = re.findall(r"^\+\+\+ b/([^\t\r\n]+)", text, re.M)
    deleted = re.findall(r"^--- a/([^\t\r\n]+)\n\+\+\+ /dev/null", text, re.M)
    paths = list(dict.fromkeys(paths + deleted))
    source = [p for p in paths if not is_test(p) and not p.startswith(("docs/", ".github/"))]
    return {
        "paths": paths,
        "source_paths": source,
        "files": len(paths),
        "source_files": len(source),
        "added": sum(
            line.startswith("+") and not line.startswith("+++") for line in text.splitlines()
        ),
        "deleted": sum(
            line.startswith("-") and not line.startswith("---") for line in text.splitlines()
        ),
    }


def is_test(path):
    p = Path(path)
    return "tests" in p.parts or p.name.startswith("test_") or p.name.endswith("_test.py")


def trajectory(path):
    trace = load(path)
    calls = []
    for step in trace["steps"]:
        for call in step.get("tool_calls", []):
            observation = step.get("observation", {}).get("content", "")
            try:
                observation = json.loads(observation)
            except (ValueError, TypeError):
                pass
            calls.append(
                {
                    "ordinal": len(calls) + 1,
                    "step_id": step["step_id"],
                    "name": call["function_name"],
                    "arguments": call.get("arguments", {}),
                    "elapsed_s": call.get("extra", {}).get("elapsed_s"),
                    "observation": observation,
                }
            )
    return calls


def main():
    paths = [
        ROOT / "data/raw/tasks.jsonl",
        OLD / "task_results.json",
        NEW / "rescoring_task_results.json",
        AUDIT / "environment_results.json",
    ]
    tasks = [json.loads(line) for line in paths[0].read_text().splitlines()]
    old, new, audit = [load(path) for path in paths[1:]]
    ids = [t["instance_id"] for t in tasks]
    assert len(ids) == len(set(ids)) == 129
    for rows in (old, new, audit):
        assert [r["instance_id"] for r in rows] == ids
    verified = {}
    for directory in (OLD, NEW):
        manifest_path = directory / "checkpoint_sha256.json"
        hashes = load(manifest_path)
        for name, digest in hashes.items():
            assert (directory / name).resolve().is_relative_to(directory.resolve())
            assert sha(directory / name) == digest, name
        verified[str(directory.relative_to(ROOT))] = len(hashes)
        paths.append(manifest_path)

    features, cases = [], []
    for task, before, after, env in zip(tasks, old, new, audit, strict=True):
        instance_id = task["instance_id"]
        key = hashlib.sha256(instance_id.encode()).hexdigest()[:24]
        original = OLD / f"tasks/{key}/agent/attempt_001"
        rescored = NEW / f"tasks/{key}/agent/attempt_001"
        trace = original / f"traces/trace_{instance_id}.json"
        calls = trajectory(trace)
        gold = patch_info(task["patch"])
        agent = patch_info(after["agent_patch"])
        assert before["agent_patch"] == after["agent_patch"]
        assert sha(rescored / "agent.patch") == after["agent_patch_sha256"]
        issues, statuses = [], Counter()
        for path in sorted((rescored / "junit").glob("*.xml")):
            for case in ET.parse(path).getroot().iter("testcase"):
                kind = next(
                    (k for k in ("failure", "error", "skipped") if case.find(k) is not None),
                    "passed",
                )
                statuses[kind] += 1
                if kind in ("failure", "error"):
                    node = case.find(kind)
                    issues.append(
                        {
                            "node": case.get("classname", "") + "::" + case.get("name", ""),
                            "kind": kind,
                            "message": node.get("message", ""),
                            "text": node.text or "",
                        }
                    )
        edits = [c for c in calls if c["name"] in ("edit_file", "write_file")]
        commands = [c for c in calls if c["name"] == "run_command"]
        test_commands = [
            c for c in commands if re.search(r"pytest|unittest", c["arguments"].get("command", ""))
        ]
        dependency = [
            c
            for c in calls
            if re.search(r"ModuleNotFoundError|ImportError|No module named", str(c["observation"]))
        ]
        title = task["problem_statement"].splitlines()[0]
        overlap = set(gold["source_paths"]) & set(agent["source_paths"])
        f = {
            "instance_id": instance_id,
            "repo": task["repo"],
            "created_at": task["created_at"],
            "title": title,
            "problem_chars": len(task["problem_statement"]),
            "problem_without_comments_chars": len(
                re.sub(r"<!--.*?-->", "", task["problem_statement"], flags=re.S).strip()
            ),
            "gold_files": gold["files"],
            "gold_source_files": gold["source_files"],
            "gold_changed_lines": gold["added"] + gold["deleted"],
            "agent_files": agent["files"],
            "agent_changed_lines": agent["added"] + agent["deleted"],
            "gold_source_overlap": len(overlap),
            "gold_source_recall": len(overlap) / len(gold["source_paths"])
            if gold["source_paths"]
            else None,
            "resolved_original": before["resolved"],
            "resolved": after["resolved"],
            "empty_resolved": env["empty"]["resolved"],
            "gold_resolved": env["gold"]["resolved"],
            "generation_outcome": before["outcome"],
            "generation_error": before.get("error_message"),
            "test_exit_code": after["test_exit_code"],
            "empty_patch": not bool(after["agent_patch"].strip()),
            "agent_seconds": before["timing"].get("agent_seconds"),
            "tool_calls": before["tool_calls"],
            "trace_tool_calls": len(calls),
            "first_edit_tool_ordinal": edits[0]["ordinal"] if edits else None,
            "edit_file_write_file_calls": len(edits),
            "test_command_calls": len(test_commands),
            "generation_import_error": bool(dependency),
            "submit_patch_calls": sum(c["name"] == "submit_patch" for c in calls),
            "changed_test_files": sum(is_test(p) for p in agent["paths"]),
        }
        features.append(f)
        cases.append(
            {
                **f,
                "problem_statement": task["problem_statement"],
                "gold": gold,
                "agent": agent,
                "gold_patch": task["patch"],
                "agent_patch": after["agent_patch"],
                "test_patch": task["test_patch"],
                "junit_statuses": dict(statuses),
                "issues": issues,
                "test_output": after["test_output"],
                "calls": calls,
                "original_directory": str(original.relative_to(ROOT)),
                "rescored_directory": str(rescored.relative_to(ROOT)),
            }
        )
    write_json("cases.json", cases)
    with (HERE / "task_features.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(features[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(features)

    def table(key):
        groups = defaultdict(list)
        for row in features:
            groups[key(row)].append(row)
        return [
            {
                "group": k,
                "n": len(v),
                "resolved": sum(r["resolved"] for r in v),
                "failed": sum(not r["resolved"] for r in v),
                "resolution_rate": sum(r["resolved"] for r in v) / len(v),
            }
            for k, v in groups.items()
        ]

    summary = {
        "n": len(tasks),
        "resolved_original": sum(f["resolved_original"] for f in features),
        "resolved": sum(f["resolved"] for f in features),
        "by_repo": table(lambda f: f["repo"]),
        "gold_all_pass": all(f["gold_resolved"] for f in features),
        "empty_pass_ids": [f["instance_id"] for f in features if f["empty_resolved"]],
        "by_problem_length": table(
            lambda f: (
                "<=200"
                if f["problem_chars"] <= 200
                else "201-500"
                if f["problem_chars"] <= 500
                else "501-1500"
                if f["problem_chars"] <= 1500
                else ">1500"
            )
        ),
        "by_source_files": table(lambda f: str(min(f["gold_source_files"], 4))),
        "by_gold_lines": table(
            lambda f: (
                "<=20"
                if f["gold_changed_lines"] <= 20
                else "21-100"
                if f["gold_changed_lines"] <= 100
                else "101-500"
                if f["gold_changed_lines"] <= 500
                else ">500"
            )
        ),
        "by_overlap": table(
            lambda f: (
                "empty"
                if f["empty_patch"]
                else "zero"
                if not f["gold_source_overlap"]
                else "partial"
                if f["gold_source_recall"] < 1
                else "all"
            )
        ),
        "by_tool_limit": table(lambda f: f["tool_calls"] >= 28),
        "by_generation_outcome": table(lambda f: f["generation_outcome"]),
        "by_generation_import_error": table(lambda f: f["generation_import_error"]),
        "by_test_command": table(lambda f: bool(f["test_command_calls"])),
        "by_test_exit": table(lambda f: f["test_exit_code"]),
        "by_changed_test_files": table(lambda f: bool(f["changed_test_files"])),
        "by_submit": table(lambda f: bool(f["submit_patch_calls"])),
        "missing_fields": {k: sum(k not in t for t in tasks) for k in tasks[0]},
        "empty_fields": {k: sum(not t.get(k) for t in tasks) for k in tasks[0]},
        "duplicate_problems": {
            k: v for k, v in Counter(t["problem_statement"] for t in tasks).items() if v > 1
        },
        "duplicate_base_commits": [
            {
                "repo": k[0],
                "base_commit": k[1],
                "ids": [t["instance_id"] for t in tasks if (t["repo"], t["base_commit"]) == k],
            }
            for k, v in Counter((t["repo"], t["base_commit"]) for t in tasks).items()
            if v > 1
        ],
        "date_range": [min(t["created_at"] for t in tasks), max(t["created_at"] for t in tasks)],
        "quantiles": {
            key: {
                "min": float(np.min(values)),
                "median": float(np.median(values)),
                "p90": float(np.quantile(values, 0.9)),
                "max": float(np.max(values)),
            }
            for key in (
                "problem_chars",
                "gold_files",
                "gold_source_files",
                "gold_changed_lines",
                "agent_files",
                "agent_changed_lines",
                "agent_seconds",
                "tool_calls",
            )
            if (values := [f[key] for f in features if f[key] is not None])
        },
        "source_sha256": {str(p.relative_to(ROOT)): sha(p) for p in paths},
        "verified_checkpoint_files": verified,
    }
    write_json("summary.json", summary)
    failed = [c for c in cases if not c["resolved"]]
    for start in range(0, len(failed), 15):
        blocks = []
        for c in failed[start : start + 15]:
            unique = list(
                dict.fromkeys(i["message"] + " | " + i["text"][-850:] for i in c["issues"])
            )
            blocks.append(
                f"\n### {c['instance_id']} | {c['title']}"
                f"\nPROBLEM {c['problem_statement'][:1500]}"
                f"\nGOLD FILES {c['gold']['source_paths']}"
                f"\nAGENT FILES {c['agent']['paths']}"
                f"\nSTATS outcome={c['generation_outcome']} tool={c['tool_calls']}"
                f" time={c['agent_seconds']} exit={c['test_exit_code']}"
                f" empty={c['empty_patch']}\nERRORS "
                + "\n".join(unique[:4])[:1800]
                + "\nGOLD DIFF\n"
                + c["gold_patch"][:2200]
                + "\nAGENT DIFF\n"
                + c["agent_patch"][:2200]
                + ("\nOUTPUT TAIL\n" + c["test_output"][-1500:] if not unique else "")
            )
        (HERE / f"review_{start // 15 + 1}.txt").write_text("\n".join(blocks))
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
