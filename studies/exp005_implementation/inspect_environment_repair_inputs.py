"""Inspect local immutable metadata only, without running external task code."""
import hashlib
import json
from pathlib import Path

import yaml

EXP = Path("experiments/exp005_external_rebench_edit_sft")
ART = EXP / "artifacts"
issues = [
    "databricks__dbt-databricks-935",
    "tox-dev__sphinx-autodoc-typehints-474",
    "meltano__sdk-1881",
    "qiskit__qiskit-terra-5662",
]
config = yaml.safe_load((EXP / "config.yaml").read_text())
plan = json.loads((ART / "dependency_consolidation_plan.json").read_text())
state = json.loads((ART / "teacher_preparation_state.json").read_text())
metrics = json.loads((EXP / "metrics.json").read_text())
tasks_path = ART / "external_inputs/tasks.jsonl"
print("tasks_sha", hashlib.sha256(tasks_path.read_bytes()).hexdigest())
tasks = {
    t["instance_id"]: t for t in map(json.loads, tasks_path.read_text().splitlines())
    if t["instance_id"] in issues
}
for part in plan["source_parts"]:
    raw = Path(part["manifest_path"]).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == part["manifest_sha256"]
    manifest = json.loads(raw)
    selected = [issue for issue in issues if f"dependency_receipts/{issue}.json" in manifest["files"]]
    if not selected:
        continue
    print("part", part["kernel"], part["manifest_sha256"], "keys", list(manifest))
    print("metadata", {k: v for k, v in manifest["files"].items()
                       if k in ("tasks.jsonl", "repositories.json", "public_tasks.jsonl")})
    for issue in selected:
        task = tasks[issue]
        print(json.dumps({"instance_id": issue, "install_config": task["install_config"],
                          "snapshot_file": task.get("snapshot_file"),
                          "file_count": sum(k.startswith((f"wheels/{issue}/", "interpreters/"))
                                            for k in manifest["files"]),
                          "task_keys": list(task)}, ensure_ascii=False))
print("runner", metrics["evidence"]["execution"]["runner"])
print("state", state["phase"], state["data"]["phase"], len(state["jobs"]))
print("runtime", config["runtime"]["kaggle"]["official_wheels"])
print("official", config["runtime"].get("official_wheels"))
print("inspect", Path("/tmp/exp005-inspect-before-repair.json").read_text()[:1600])
