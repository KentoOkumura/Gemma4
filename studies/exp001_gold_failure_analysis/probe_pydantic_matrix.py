"""Check whether actual v1/v2 JUnit passes cover this task's required tests."""

import ast
import copy
import hashlib
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp001_budget_fit_baseline"
OUT = EXP / "artifacts/remaining_failure_analysis_v6"
id = "fastapi_14186"
key = hashlib.sha256(id.encode()).hexdigest()[:24]
source = ast.parse((EXP / "artifacts/repair_inputs/verification.py").read_text())
names = {"_extract_test_functions_from_patch", "_node_matches_requirement", "_validate_junit_xml"}
ns = {"re": re}
exec(
    compile(
        ast.Module(
            body=[n for n in source.body if isinstance(n, ast.FunctionDef) and n.name in names],
            type_ignores=[],
        ),
        "<official_verifier>",
        "exec",
    ),
    ns,
)
task = next(
    json.loads(line)
    for line in (ROOT / "data/raw/tasks.jsonl").read_text().splitlines()
    if json.loads(line)["instance_id"] == id
)
requirements = tuple(task.get("FAIL_TO_PASS", [])) + tuple(task.get("PASS_TO_PASS", []))
if not requirements:
    requirements = tuple(ns["_extract_test_functions_from_patch"](task["test_patch"]))
merged = ET.Element("testsuites")
inputs = []
for version in (5, 6):
    directory = EXP / f"artifacts/kaggle_audit_v{version}/artifacts"
    checksums = json.loads((directory / "audit_checkpoint_sha256.json").read_text())
    for path in (directory / f"tasks/{key}/gold/attempt_001/junit").glob("*.xml"):
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest != checksums[str(path.relative_to(directory))]:
            raise ValueError("Saved JUnit bytes changed")
        root = ET.parse(path).getroot()
        inputs.append({"version": version, "path": str(path.relative_to(EXP)), "sha256": digest})
        for suite in root.iter("testsuite"):
            merged.append(copy.deepcopy(suite))
if len(inputs) != 2:
    raise ValueError("Both Pydantic environments are needed")
passed = {
    (case.get("classname"), case.get("name"))
    for case in merged.iter("testcase")
    if all(case.find(kind) is None for kind in ("failure", "error", "skipped"))
}
removed = []
for suite in merged.iter("testsuite"):
    for case in list(suite):
        skip = case.find("skipped")
        if (
            skip is not None
            and skip.get("message") in {"requires Pydantic v1", "requires Pydantic v2"}
            and (case.get("classname"), case.get("name")) in passed
        ):
            removed.append(
                {
                    "node": case.get("classname", "") + "::" + case.get("name", ""),
                    "reason": skip.get("message"),
                }
            )
            suite.remove(case)
    for attribute, count in (
        ("tests", len(suite.findall("testcase"))),
        ("skipped", sum(c.find("skipped") is not None for c in suite.findall("testcase"))),
    ):
        suite.set(attribute, str(count))
validation = ns["_validate_junit_xml"](
    ET.tostring(merged, encoding="unicode"), requirements, (), ""
)
report = {
    "scope": (
        "Diagnostic coverage check across saved gold runs; "
        "not a new task score or a current-environment audit"
    ),
    "instance_id": id,
    "input_evidence": inputs,
    "required_nodes": requirements,
    "removed_complementary_skips": removed,
    "all_required_nodes_actually_passed": validation[0],
    "validation_error": validation[1],
}
(OUT / "pydantic_matrix_probe.json").write_text(
    json.dumps(report, ensure_ascii=False, indent=2) + "\n"
)
print(json.dumps(report, ensure_ascii=False, indent=2))
