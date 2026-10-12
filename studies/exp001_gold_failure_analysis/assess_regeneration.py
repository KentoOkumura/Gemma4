"""Inspect completed CPU audit and old tool observations before spending GPU quota."""

import argparse
import hashlib
import json
import re
import runpy
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp001_budget_fit_baseline"
OLD = EXP / "artifacts/kaggle_v2/artifacts"
AUDIT = EXP / "artifacts/kaggle_audit_v5/artifacts"
parser = argparse.ArgumentParser()
parser.add_argument("--record-metrics", action="store_true")
args = parser.parse_args()


def load(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


patterns = {
    "missing_inline_snapshot": r"No module named ['\"]inline_snapshot['\"]",
    "missing_dirty_equals": r"No module named ['\"]dirty_equals['\"]",
    "httpbin_fixture": r"recursive dependency involving fixture ['\"]httpbin",
    "async_plugin": r"async def functions are not natively supported",
    "host_requests": r"/usr/local/lib/python3\.12/(?:dist|site)-packages/requests/",
    "host_httpx": r"/usr/local/lib/python3\.12/(?:dist|site)-packages/httpx/",
    "missing_dependencies": r"(?:ModuleNotFoundError|ImportError):",
}
audit_rows = load(AUDIT / "environment_results.json")
old_rows = load(OLD / "task_results.json")
old_by_id = {row["instance_id"]: row for row in old_rows}
manifest = load(AUDIT / "audit_manifest.json")
checksums = load(AUDIT / "audit_checkpoint_sha256.json")
for name in ("environment_results.json", "environment_summary.json", "audit_manifest.json"):
    if sha(AUDIT / name) != checksums[name]:
        raise ValueError(f"Audit summary evidence changed: {name}")
runtime = runpy.run_path(
    str(EXP / "artifacts/remaining_failure_analysis_v5/audit_source_v5.py"),
    run_name="audit_integrity",
)
if runtime["evaluation_source_sha"]() != manifest["repair_source_sha256"]:
    raise ValueError("Fetched audit does not match current repair source")
changed_files = [
    n for n, digest in checksums.items() if (AUDIT / n).exists() and sha(AUDIT / n) != digest
]
if changed_files:
    raise ValueError(f"Audit checkpoint bytes changed: {changed_files[:3]}")
tasks_path = ROOT / "data/raw/tasks.jsonl"
tasks = [json.loads(line) for line in tasks_path.read_text().splitlines()]
if sha(tasks_path) != manifest["tasks_sha256"]:
    raise ValueError("Audit task file differs from public tasks")
ids = [row["instance_id"] for row in audit_rows]
if ids != manifest["task_ids"] or ids != [t["instance_id"] for t in tasks] or len(set(ids)) != 129:
    raise ValueError("Audit task identity/order changed")
for row, task in zip(audit_rows, tasks, strict=True):
    for mode in ("gold", "empty"):
        if row[mode]["state"] != "finished":
            raise ValueError("Audit has unfinished tasks")
        if row[mode]["agent_patch"] != (task["patch"] if mode == "gold" else ""):
            raise ValueError("Audit patch does not match its specified mode")
summary = load(AUDIT / "environment_summary.json")
for mode in ("gold", "empty"):
    if sum(row[mode]["resolved"] for row in audit_rows) != summary[f"{mode}_pass"]:
        raise ValueError("Audit summary count mismatch")
failures = []
for row in audit_rows:
    if row["gold"]["resolved"]:
        continue
    issues = []
    result_paths = [
        p
        for p in AUDIT.glob("tasks/*/gold/attempt_001/result.json")
        if load(p)["instance_id"] == row["instance_id"]
    ]
    for path in result_paths:
        for xml in path.parent.glob("junit/*.xml"):
            for case in ET.parse(xml).getroot().iter("testcase"):
                for child in case:
                    if child.tag in {"failure", "error", "skipped"}:
                        body = child.text or ""
                        issues.append(
                            {
                                "node": case.get("classname", "") + "::" + case.get("name", ""),
                                "kind": child.tag,
                                "message": child.get("message", ""),
                                "tail": body[-1100:],
                            }
                        )
    failures.append(
        {
            "instance_id": row["instance_id"],
            "error": row["gold"].get("error_message"),
            "issues": issues,
            "test_tail": row["gold"].get("test_output", "")[-1500:] if not issues else "",
        }
    )
observations = []
trace_count = 0
for trace_path in sorted(OLD.glob("tasks/*/agent/attempt_001/traces/*.json")):
    trace_count += 1
    task_id = load(trace_path.parent.parent / "result.json")["instance_id"]
    trace = load(trace_path)
    for step in trace["steps"]:
        observation = step.get("observation")
        if not observation:
            continue
        if observation.get("extra", {}).get("tool_name") != "run_command":
            continue
        try:
            response = json.loads(observation["content"])
        except (ValueError, KeyError):
            continue
        details = response.get("details", {})
        text = "\n".join(str(details.get(key, "")) for key in ("stdout", "stderr"))
        if not text:
            text = response.get("error_message", "")
        matches = [label for label, pattern in patterns.items() if re.search(pattern, text)]
        if not matches:
            continue
        observations.append(
            {
                "instance_id": task_id,
                "step_id": step["step_id"],
                "tool_calls": step.get("tool_calls", []),
                "matched": matches,
                "old_resolved": old_by_id[task_id]["resolved"],
                "exit_code": details.get("exit_code"),
                "missing_modules": sorted(
                    set(re.findall(r"ModuleNotFoundError: No module named ['\"]([^'\"]+)", text))
                ),
                "observation": observation,
                "trace_path": str(trace_path.relative_to(EXP)),
                "trace_sha256": sha(trace_path),
            }
        )
report = {
    "scope": "Saved CPU audit and old generation observations; no GPU run or new agent score.",
    "audit_summary": summary,
    "audit_summary_identity_verified": True,
    "audit_evidence_missing_files": [n for n in checksums if not (AUDIT / n).exists()],
    "audit_failures": failures,
    "old_generation_traces": trace_count,
    "old_generation_observed_errors": observations,
    "observed_tasks_by_pattern": {
        label: sorted({r["instance_id"] for r in observations if label in r["matched"]})
        for label in patterns
    },
    "proposed_first_action": "Rescore all saved 129 patches on CPU after evaluation repair.",
}
old_gold = {
    load(path)["instance_id"]: load(path)["resolved"]
    for path in OLD.glob("tasks/*/gold/attempt_001/result.json")
}
report["gold_transitions"] = {
    "fail_to_pass": [
        r["instance_id"]
        for r in audit_rows
        if not old_gold[r["instance_id"]] and r["gold"]["resolved"]
    ],
    "pass_to_fail": [
        r["instance_id"]
        for r in audit_rows
        if old_gold[r["instance_id"]] and not r["gold"]["resolved"]
    ],
    "still_fail": [
        r["instance_id"]
        for r in audit_rows
        if not old_gold[r["instance_id"]] and not r["gold"]["resolved"]
    ],
}
out = EXP / "artifacts/regeneration_assessment.json"
out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
if args.record_metrics:
    metrics_path = EXP / "metrics.json"
    metrics = load(metrics_path)
    repair = metrics["evidence"]["evaluation_environment_repair"]
    repair["environment_ready"] = False
    repair["gpu_regeneration_started"] = False
    repair["regeneration_assessment"] = {
        "path": str(out.relative_to(EXP)),
        "sha256": sha(out),
        "gpu_regeneration_required_now": False,
        "next_step": (
            "Resolve remaining CPU audit failures, then rescore saved 129 agent patches on CPU."
        ),
        "generation_environment_effect_not_measured_by_rescoring": True,
        "confirmed_generation_dependency_failure_ids": ["fastapi_14371", "fastapi_14583"],
    }
    metrics_path.write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n")
print(
    json.dumps(
        {
            "gold_pass": report["audit_summary"]["gold_pass"],
            "empty_pass": report["audit_summary"]["empty_pass"],
            "trace_count": trace_count,
            "gold_transitions": report["gold_transitions"],
            "generation_tasks_with_matches": len({r["instance_id"] for r in observations}),
            "observed_tasks_by_pattern": report["observed_tasks_by_pattern"],
            "audit_failures": [
                {
                    "instance_id": f["instance_id"],
                    "error": f["error"],
                    "issue_nodes": [i["node"] for i in f["issues"]],
                    "test_tail": f["test_tail"][-300:],
                }
                for f in failures
            ],
            "missing_modules_by_task": [
                {
                    k: r[k]
                    for k in (
                        "instance_id",
                        "step_id",
                        "missing_modules",
                        "old_resolved",
                        "exit_code",
                    )
                }
                for r in observations
                if r["missing_modules"]
            ],
            "direct_generation_examples": [
                {
                    k: r[k]
                    for k in (
                        "instance_id",
                        "step_id",
                        "tool_calls",
                        "matched",
                        "old_resolved",
                        "exit_code",
                    )
                }
                for r in observations
                if r["instance_id"] in {"fastapi_14583", "fastapi_14371"}
            ],
        },
        ensure_ascii=False,
        indent=2,
    )
)
