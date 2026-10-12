"""Extract abnormal pytest exits from the already verified saved-patch results."""

import hashlib
import json
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp001_budget_fit_baseline"
OUTPUT = EXP / "artifacts/kaggle_rescore_v1/artifacts"
rows = json.loads((OUTPUT / "rescoring_task_results.json").read_text())
details = []
for row in rows:
    if row["test_exit_code"] not in (2, 3, 124):
        continue
    key = hashlib.sha256(row["instance_id"].encode()).hexdigest()[:24]
    directory = OUTPUT / f"tasks/{key}/agent/attempt_001"
    issues = []
    for path in sorted((directory / "junit").glob("*.xml")):
        for case in ET.parse(path).getroot().iter("testcase"):
            for kind in ("error", "failure"):
                node = case.find(kind)
                if node is not None:
                    issues.append(
                        {"kind": kind, "message": node.get("message", ""), "text": node.text or ""}
                    )
    imports_path = directory / "sandbox_imports.json"
    imports = json.loads(imports_path.read_text()) if imports_path.exists() else None
    detail = {
        "instance_id": row["instance_id"],
        "test_exit_code": row["test_exit_code"],
        "error_message": row.get("error_message"),
        "issues": issues,
        "import_exit_code": imports["exit_code"] if imports else None,
        "test_output": row["test_output"],
    }
    details.append(detail)
path = EXP / "artifacts/rescoring_abnormal_exits_v1.json"
path.write_text(json.dumps(details, ensure_ascii=False, indent=2) + "\n")
for detail in details:
    print(
        json.dumps(
            {
                **{
                    k: detail[k]
                    for k in ("instance_id", "test_exit_code", "import_exit_code", "error_message")
                },
                "issues": [
                    {"kind": i["kind"], "message": i["message"], "text_tail": i["text"][-1500:]}
                    for i in detail["issues"][:2]
                ],
                "output_tail": detail["test_output"][-2400:] if not detail["issues"] else None,
            },
            ensure_ascii=False,
        )
    )
