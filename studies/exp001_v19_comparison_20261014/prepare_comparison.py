"""Prepare checked per-task tables for the repository comparison command."""

import csv
import json

from analyze import EXP, OUT, PAIR, SOURCES, TASKS, load, sha

paired = list(csv.DictReader(PAIR.open()))
config = EXP / "artifacts/rescore_v1/execution_config_local.yaml"
source = EXP / "exp003_v19_reference_reproduction_rescore.py"
for name, label in [("exp001", "budget_fit"), ("v19", "v19")]:
    scored_path = (
        EXP
        / f"artifacts/rescore_v1/output/artifacts/common_rescore/{label}"
        / "rescoring_task_results.json"
    )
    scored = {r["instance_id"]: r for r in load(scored_path)}
    original = {r["instance_id"]: r for r in load(SOURCES[name] / "task_results.json")}
    rows = []
    for p in paired:
        task_id = p["instance_id"]
        r = scored[task_id]
        assert r["agent_patch"] == original[task_id]["agent_patch"]
        assert r["resolved"] == (p[label + "_resolved"] == "True")
        rows.append({"instance_id": task_id, "repo": p["repo"], "resolved": int(r["resolved"])})
    table = OUT / f"{name}_evaluated.csv"
    with table.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["instance_id", "repo", "resolved"])
        writer.writeheader()
        writer.writerows(rows)
    manifest = {
        "schema_version": 1,
        "table": {"path": table.name, "sha256": sha(table)},
        "unit_column": "instance_id",
        "group_column": "repo",
        "metrics": {"resolved": "max"},
        "evaluation_kind": "public_development_saved_patch_diagnostic",
        "expected_unit_count": 129,
        "fixed_conditions": {
            "evaluation_set": sha(TASKS),
            "labels": "official public task test_patch; tasks_sha256=" + sha(TASKS),
            "split": "all 129 public development tasks; no held-out split",
            "evaluator": "common rescore v1; source_sha256="
            + sha(source)
            + "; execution_config_sha256="
            + sha(config),
            "aggregation_unit": (
                "one instance_id; unweighted binary resolved; retain empty-patch controls"
            ),
            "prediction_stage": (
                "first saved patch, independently rescored with common 300s verifier"
            ),
            "fixed_inputs": (
                "same official tasks, base commits and repaired_v3 verification; "
                "generation conditions deliberately not asserted equal"
            ),
        },
        "source_result_sha256": sha(scored_path),
    }
    (OUT / f"{name}_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
print(
    "Verified all 129 saved patches unchanged "
    "and paired labels match both common rescoring outputs."
)
