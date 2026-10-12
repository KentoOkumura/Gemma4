"""Verify CPU rescoring against the original patches, raw tests and audited policy."""

import argparse
import ast
import hashlib
import json
import re
import runpy
import sys
import types
from collections import Counter
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp001_budget_fit_baseline"
parser = argparse.ArgumentParser()
parser.add_argument("--version", type=int, required=True)
args = parser.parse_args()
PACKAGE = EXP / f"artifacts/kaggle_rescore_v{args.version}"
OUTPUT = PACKAGE / "artifacts"
ORIGINAL = EXP / "artifacts/kaggle_v2/artifacts"


def load(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


checksums = load(OUTPUT / "checkpoint_sha256.json")
for name, digest in checksums.items():
    path = OUTPUT / name
    require(path.resolve().is_relative_to(OUTPUT.resolve()), "Checkpoint path escapes output")
    require(path.exists() and sha(path) == digest, f"Missing or changed checkpoint: {name}")
manifest = load(OUTPUT / "rescoring_manifest.json")
metrics = load(EXP / "metrics.json")
run = metrics["evidence"]["evaluation_environment_repair"]["runs"][f"rescore_v{args.version}"]
source = PACKAGE / "exp001_budget_fit_baseline_rescore.py"
for path, field in ((source, "source_sha256"), (PACKAGE / "config.yaml", "config_sha256")):
    require(sha(path) == manifest[field] == run[field], f"Executed {field} differs from push")
runtime = runpy.run_path(str(source), run_name="rescoring_integrity")
config = yaml.safe_load((PACKAGE / "config.yaml").read_text())
require(runtime["evaluation_source_sha"]() == manifest["repair_source_sha256"], "Repair changed")
tasks_path = ROOT / "data/raw/tasks.jsonl"
tasks = [json.loads(line) for line in tasks_path.read_text().splitlines()]
ids = [task["instance_id"] for task in tasks]
require(len(ids) == len(set(ids)) == 129, "Task denominator or uniqueness changed")
require(sha(tasks_path) == manifest["tasks_sha256"], "Public task bytes changed")
require(manifest["task_ids"] == ids, "Public task order changed")
payload_path = EXP / "artifacts/saved_patch_input/saved_patches.json"
require(
    sha(payload_path) == manifest["patch_input_sha256"] == run["patch_input_sha256"],
    "Input changed",
)
payload = load(payload_path)
require(
    {k: v for k, v in payload.items() if k != "records"} == manifest["original_generation"],
    "Original generation provenance changed",
)
for name, field in (
    ("task_results.json", "original_results_sha256"),
    ("checkpoint_sha256.json", "original_checkpoint_sha256"),
    ("manifest.json", "original_manifest_sha256"),
):
    require(sha(ORIGINAL / name) == payload[field], f"Original {name} changed")
original_rows = load(ORIGINAL / "task_results.json")
rows = load(OUTPUT / "rescoring_task_results.json")
records = payload["records"]
for collection in (rows, records, original_rows):
    require([row["instance_id"] for row in collection] == ids, "Result identity or order changed")
cache_path = OUTPUT / "reused_environment_audit.json"
require(sha(cache_path) == manifest["audit_sha256"] == run["audit_cache_sha256"], "Audit changed")
cache = load(cache_path)
audit_manifest = cache["manifest"]
excluded = {"audit_dir", "audit_sha256"}
require(
    {k: v for k, v in config["runtime"]["evaluation_environment"].items() if k not in excluded}
    == {k: v for k, v in audit_manifest["environment"].items() if k not in excluded},
    "Audited evaluation policy changed",
)
for field in ("python", "tasks_sha256", "task_ids", "repair_source_sha256"):
    require(manifest[field] == audit_manifest[field], f"Audited {field} changed")
verification_path = EXP / "artifacts/repair_inputs/verification.py"
require(sha(verification_path) == audit_manifest["verification_source_sha256"], "Verifier changed")
tree = ast.parse(verification_path.read_text())
names = {"_extract_test_functions_from_patch", "_node_matches_requirement", "_validate_junit_xml"}
namespace = {"re": re}
exec(
    compile(
        ast.Module(
            body=[n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names],
            type_ignores=[],
        ),
        "<fixed_official_verifier>",
        "exec",
    ),
    namespace,
)
# The conditional-skip helper imports just this fixed official extraction function.
verification = types.ModuleType("swegemma.harness.verification")
verification._extract_test_functions_from_patch = namespace["_extract_test_functions_from_patch"]
sys.modules[verification.__name__] = verification

by_repo, junit_verified, import_verified = {}, [], []
exit_codes = Counter()
for task, old, saved, new in zip(tasks, original_rows, records, rows, strict=True):
    id = task["instance_id"]
    key = hashlib.sha256(id.encode()).hexdigest()[:24]
    directory = OUTPUT / f"tasks/{key}/agent/attempt_001"
    old_directory = ORIGINAL / f"tasks/{key}/agent/attempt_001"
    require(new["state"] == "finished", f"Unfinished rescoring: {id}")
    require(old["repo"] == saved["repo"] == new["repo"] == task["repo"], f"Repo changed: {id}")
    require(
        old["agent_patch"] == saved["agent_patch"] == new["agent_patch"], f"Patch changed: {id}"
    )
    require(
        sha(directory / "agent.patch")
        == sha(old_directory / "agent.patch")
        == saved["agent_patch_sha256"]
        == new["agent_patch_sha256"],
        f"Patch bytes changed: {id}",
    )
    require(
        sha(old_directory / "result.json") == saved["original_result_sha256"], f"Old result: {id}"
    )
    require(saved["old_resolved"] == old["resolved"], f"Old outcome changed: {id}")
    require(load(directory / "result.json") == new, f"Task checkpoint differs: {id}")
    require(
        load(directory / "original_generation.json")
        == {k: v for k, v in saved.items() if k != "agent_patch"},
        f"Task provenance differs: {id}",
    )
    for name, digest in new["evidence_sha256"].items():
        require(sha(directory / name) == digest, f"Task evidence differs: {id}/{name}")
    group = by_repo.setdefault(new["repo"], {"denominator": 0, "resolved": 0})
    group["denominator"] += 1
    group["resolved"] += new["resolved"] is True
    exit_codes[str(new.get("test_exit_code"))] += 1
    if new["resolved"]:
        require(new["test_exit_code"] == 0 and new["junit_files"], f"Missing passing tests: {id}")
        for name, digest in new["junit_files"].items():
            path = directory / "junit" / name
            require(sha(path) == digest, f"JUnit changed: {id}")
            valid, error = runtime["conditional_skip_validation"](
                namespace["_validate_junit_xml"],
                path.read_text(),
                tuple(task.get("FAIL_TO_PASS", [])),
                tuple(task.get("PASS_TO_PASS", [])),
                task["test_patch"],
                config["runtime"]["evaluation_environment"]["conditional_skip"],
            )
            require(valid, f"Passing task has invalid required JUnit nodes: {id}: {error}")
        junit_verified.append(id)
        imports = load(directory / "sandbox_imports.json")
        require(imports["exit_code"] == 0, f"Passing task import probe failed: {id}")
        observed = json.loads(imports["stdout"])
        workspace = Path(observed["python_executable"]).parents[2] / "workspace"
        require(
            observed["imports"]
            and all(Path(p).is_relative_to(workspace) for p in observed["imports"].values()),
            f"Passing task imports a different repository: {id}",
        )
        import_verified.append(id)
    for mode in ("gold", "empty"):
        reused = load(OUTPUT / f"tasks/{key}/{mode}/attempt_001/result.json")
        require(
            reused["reused_cpu_audit_sha256"] == manifest["audit_sha256"], "Audit reference changed"
        )

for group in by_repo.values():
    group["resolution_rate"] = group["resolved"] / group["denominator"]
summary = load(OUTPUT / "rescoring_summary.json")
resolved = sum(r["resolved"] is True for r in rows)
old_resolved = sum(r["resolved"] is True for r in original_rows)
transitions = {
    "fail_to_pass": [
        n["instance_id"]
        for o, n in zip(original_rows, rows, strict=True)
        if not o["resolved"] and n["resolved"]
    ],
    "pass_to_fail": [
        n["instance_id"]
        for o, n in zip(original_rows, rows, strict=True)
        if o["resolved"] and not n["resolved"]
    ],
}
discriminating = set(cache["summary"]["discriminating_ids"])
recomputed = {
    "denominator": len(rows),
    "resolved": resolved,
    "resolution_rate": resolved / len(rows),
    "original_resolved": old_resolved,
    "original_resolution_rate": old_resolved / len(rows),
    "by_repo": by_repo,
    "transitions": transitions,
    "outcomes": dict(Counter(r["outcome"] for r in rows)),
    "states": dict(Counter(r["state"] for r in rows)),
    "gold_pass_empty_fail": {
        "denominator": len(discriminating),
        "resolved": sum(r["resolved"] and r["instance_id"] in discriminating for r in rows),
    },
    "execution_finished": True,
    "model_generation_run": False,
}
for field, value in recomputed.items():
    require(summary[field] == value, f"Summary differs from independent count: {field}")
require(manifest["model_generation_run"] is False, "New generation was performed")
report = {
    "kernel_version": args.version,
    "verified_checkpoint_files": len(checksums),
    "missing_or_changed_files": [],
    "source_sha256": sha(source),
    "config_sha256": sha(PACKAGE / "config.yaml"),
    "checkpoint_sha256": sha(OUTPUT / "checkpoint_sha256.json"),
    "summary_sha256": sha(OUTPUT / "rescoring_summary.json"),
    "manifest_sha256": sha(OUTPUT / "rescoring_manifest.json"),
    "patch_input_sha256": sha(payload_path),
    "original_patch_bytes_verified": len(rows),
    "passed_junit_verified": len(junit_verified),
    "workspace_imports_verified": len(import_verified),
    "test_exit_codes": dict(exit_codes),
    "summary_recomputed": True,
    "summary": summary,
    "confirmed_generation_dependency_failures": [
        {
            "instance_id": r["instance_id"],
            "rescored_resolved": r["resolved"],
            "rescored_outcome": r["outcome"],
        }
        for r in rows
        if r["instance_id"] in {"fastapi_14371", "fastapi_14583"}
    ],
    "gpu_regeneration_required_for_saved_patch_evaluation": False,
    "fresh_generation_performance_measured": False,
}
path = EXP / f"artifacts/rescoring_analysis_v{args.version}.json"
path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
print(json.dumps(report, ensure_ascii=False, indent=2))
