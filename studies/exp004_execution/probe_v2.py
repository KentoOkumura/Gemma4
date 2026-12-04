"""Inspect saved execution evidence without changing model outputs."""

import json
import zipfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp004_budget_control_local_edit"
candidate = EXP / "artifacts/kaggle_inference_v2/artifacts/budget_control_local_edit"
rows = []
for path in candidate.glob("tasks/*/agent/attempt_001/result.json"):
    row = json.loads(path.read_text())
    evidence = row.get("control_evidence", {})
    rows.append({
        "id": row["instance_id"],
        "resolved": row["resolved"],
        "outcome": row.get("outcome"),
        "tool_calls": row.get("tool_calls"),
        "scripts": evidence.get("script_requests"),
        "submit": evidence.get("submit_requests"),
        "internal": evidence.get("internal_operations"),
        "control_established": evidence.get("control_established"),
        "issues": evidence.get("counting_differences"),
    })
print(json.dumps({"available_candidate_results": len(rows), "rows": rows}, indent=2))
traces = sorted(candidate.glob("tasks/*/agent/attempt_001/traces/trace_*.json"))
if traces:
    trace = json.loads(traces[0].read_text())
    print("TRACE KEYS", list(trace))
    for step in trace.get("steps", [])[:5]:
        print(json.dumps(step, ensure_ascii=False)[:9000])

wheels = list((EXP / "artifacts/input_preflight").rglob("*.whl"))
core = ROOT / "experiments/exp002_issue_reproduction_verification/artifacts/wheelhouse_v29/adk_eval_core-0.1.0-py3-none-any.whl"
import hashlib
assert hashlib.sha256(core.read_bytes()).hexdigest() == "f22cdc3fecb3a340f2aa0dde99024ecc9a82128fe91fb10d3e252564b188b289"
wheels.append(core)
for wheel in wheels:
    with zipfile.ZipFile(wheel) as archive:
        for name in archive.namelist():
            if name.endswith(".py"):
                text = archive.read(name).decode()
                if "AdkSandboxCodeExecutor" in text or "tool_calls_used" in text or "consume_tool_call" in text:
                    print("OFFICIAL FILE", name)
                    (EXP / "artifacts" / "official_source_inspection").mkdir(exist_ok=True)
                    (EXP / "artifacts" / "official_source_inspection" / name.replace("/", "_")).write_text(text)
print("OUTCOMES", dict(Counter(row["outcome"] for row in rows)))
