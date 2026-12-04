"""Locate the observed sitecustomize warning in the exact official wheel."""

import hashlib
import json
import zipfile
from pathlib import Path

EXP = Path(__file__).resolve().parents[2] / "experiments/exp004_budget_control_local_edit"
ROOT = EXP / "artifacts/kaggle_inference_v3/artifacts/budget_control_local_edit"
manifest = json.loads((ROOT / "manifest.json").read_text())
wheel_name = "swegemma-0.2.10-py3-none-any.whl"
wheel = EXP.parent / "exp002_issue_reproduction_verification/artifacts/wheelhouse_v29" / wheel_name
expected = manifest["contract"]["wheelhouse"]["files"][wheel_name]
assert hashlib.sha256(wheel.read_bytes()).hexdigest() == expected
found = []
destination = EXP / "artifacts/official_source_inspection"
with zipfile.ZipFile(wheel) as archive:
    for name in archive.namelist():
        if not name.endswith(".py"):
            continue
        raw = archive.read(name)
        source = raw.decode()
        if "wrapt" not in source and "sitecustomize" not in source:
            continue
        path = destination / name.replace("/", "_")
        path.write_bytes(raw)
        lines = source.splitlines()
        matching = [index for index, line in enumerate(lines) if "wrapt" in line or "sitecustomize" in line]
        found.append({"source": str(path.relative_to(EXP)), "wheel_member": name,
                      "source_sha256": hashlib.sha256(raw).hexdigest(),
                      "lines": [{"line": index + 1, "text": lines[index]} for index in matching]})
old_traces = EXP / "artifacts/kaggle_inference_v2/artifacts/budget_control_local_edit"
old_warning_count = sum(
    "No module named 'wrapt'" in json.dumps(step.get("observation", {}))
    for path in old_traces.glob("tasks/*/agent/attempt_001/traces/trace_*.json")
    for step in json.loads(path.read_text())["steps"]
)
report = {"wheel_sha256": expected, "sources": found, "same_warning_steps_in_v2": old_warning_count}
(EXP / "artifacts/environment_warning_v3.json").write_text(json.dumps(report, indent=2) + "\n")
print(json.dumps(report, indent=2))
