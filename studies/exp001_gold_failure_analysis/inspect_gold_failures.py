import hashlib
import json
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

root = (
    Path(__file__).resolve().parents[2]
    / "experiments/exp001_budget_fit_baseline/artifacts/kaggle_v2/artifacts"
)
tasks = {
    r["instance_id"]: r
    for r in (json.loads(line) for line in Path("data/raw/tasks.jsonl").read_text().splitlines())
}
items = []
for path in sorted(root.glob("tasks/*/gold/attempt_001/result.json")):
    result = json.loads(path.read_text())
    assert result["agent_patch"] == tasks[result["instance_id"]]["patch"]
    if result["resolved"]:
        continue
    errors = []
    for xml in sorted((path.parent / "junit").glob("*.xml")):
        tree = ET.fromstring(xml.read_text())
        for case in tree.findall(".//testcase"):
            for kind in ["failure", "error", "skipped"]:
                node = case.find(kind)
                if node is not None:
                    errors.append(
                        {
                            "kind": kind,
                            "name": case.attrib.get("name"),
                            "classname": case.attrib.get("classname"),
                            "message": node.attrib.get("message", ""),
                            "text": node.text or "",
                        }
                    )
    item = {
        "id": result["instance_id"],
        "result_path": str(path.relative_to(root)),
        "result_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "test_exit_code": result["test_exit_code"],
        "error_message": result["error_message"],
        "collection_error": "ERROR collecting" in (result["test_output"] or ""),
        "junit_issues": errors,
    }
    items.append(item)
    if not item["collection_error"]:
        print(
            item["id"],
            json.dumps(
                {
                    "exit": item["test_exit_code"],
                    "error": item["error_message"],
                    "junit_issue_counts": dict(Counter(e["kind"] for e in errors)),
                },
                ensure_ascii=False,
            ),
        )
print("Total failures", len(items), "collection", sum(r["collection_error"] for r in items))
(root.parent.parent / "gold_failure_details_v2.json").write_text(
    json.dumps(items, indent=2, ensure_ascii=False) + "\n"
)
