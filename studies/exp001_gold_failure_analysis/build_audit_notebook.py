"""Expand tested inference helpers into a self-contained CPU audit notebook."""

import ast
import hashlib
import json
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments/exp001_budget_fit_baseline"
source = (EXP / "exp001_budget_fit_baseline_inference.py").read_text()
tree = ast.parse(source)
definitions = {
    node.name: ast.get_source_segment(source, node)
    for node in tree.body
    if isinstance(node, ast.FunctionDef)
}
imports = "\n".join(
    ast.get_source_segment(source, node)
    for node in tree.body
    if isinstance(node, (ast.Import, ast.ImportFrom))
)
imports = imports.replace(
    "from __future__ import annotations\n", "from __future__ import annotations\n\n"
)
imports = imports.replace(
    "from collections import Counter, defaultdict", "from collections import Counter"
)
imports = imports.replace("\nimport yaml", "\n\nimport yaml")
groups = {
    "2. Configuration, fixed agent packaging, and input checks": [
        "utc_now",
        "sha256_file",
        "content_sha",
        "atomic_json",
        "render_agent_files",
        "package_agent",
        "install_offline_wheels",
        "hash_tree",
        "load_public_tasks",
    ],
    "3. Isolated test dependencies and conditional skip validation": [
        "dependency_profile_settings",
        "task_dependency_profile",
        "merge_pydantic_junit",
        "repair_sandbox_certificate",
        "prepare_test_environment",
        "conditional_skip_validation",
        "install_conditional_skip_validation",
        "evaluation_source_sha",
    ],
    "4. Official verifier, independent sandboxes, and evidence": [
        "task_key",
        "attempt_dir",
        "begin_attempt",
        "primary_record",
        "outcome_of",
        "run_sync",
        "inference_task",
        "make_eval_config",
        "make_recording_evaluator",
        "save_task_result",
        "save_exception",
        "check_environment_one",
    ],
}
text = (
    "# %% [markdown]\n# # exp001: repair and audit the public evaluation environment\n"
    "# Run all 129 gold and empty patches on CPU before any model regeneration.\n"
    "# Generation settings and the four-file submission remain unchanged.\n\n"
    "# %% [markdown]\n# ## 1. Imports\n\n# %%\n" + imports + "\n\n"
)
for title, names in groups.items():
    text += (
        f"# %% [markdown]\n# ## {title}\n\n# %%\n"
        + "\n\n\n".join(definitions[name] for name in names)
        + "\n\n"
    )
text += """# %% [markdown]
# ## 5. Setup and repair evidence
# There is no model startup or GPU requirement. Record exact tasks, dependencies,
# policy and verifier source hashes so this audit can be reused after regeneration.

# %%
if __name__ == "__main__":
    if not Path("/kaggle/working").is_dir():
        raise RuntimeError("Full public audit must run on Kaggle")
    CONFIG = yaml.safe_load(Path("config.yaml").read_text())
    OUTPUT = Path(CONFIG["runtime"]["output_dir"])
    OUTPUT.mkdir(parents=True, exist_ok=True)
    SESSION = utc_now()
    STARTED = time.perf_counter()
    VERSIONS = install_offline_wheels(CONFIG)
    prepare_test_environment(CONFIG, OUTPUT)
    TASKS = load_public_tasks(CONFIG)
    AGENT_DIR, ZIP_PATH = package_agent(CONFIG, OUTPUT)
    import swegemma.harness.verification as verification
    CONTRACT = {
        "tasks_sha256": CONFIG["validation"]["tasks_sha256"],
        "task_ids": [task.instance_id for task in TASKS],
        "environment": CONFIG["runtime"]["evaluation_environment"],
        "python": platform.python_version(),
        "official_versions": VERSIONS,
        "verification_source_sha256": sha256_file(inspect.getsourcefile(verification)),
        "repair_source_sha256": evaluation_source_sha(),
        "original_wheel_sha256": CONFIG["runtime"]["original_wheel_sha256"],
        "snapshots": hash_tree(Path(CONFIG["runtime"]["data_dir"]) / "snapshots"),
        "agent_file_sha256": CONFIG["reference"]["file_sha256"],
    }
    atomic_json(OUTPUT / "audit_manifest.json", CONTRACT)

# %% [markdown]
# ## 6. Evaluate gold and empty patches in separate fresh sandboxes
# Retain every task in the denominator. Errors never become passes. Print and
# persist results after each evaluation. Gold data never enter an agent session.

# %%
if __name__ == "__main__":
    for INDEX, TASK in enumerate(TASKS, start=1):
        for MODE in CONFIG["runtime"]["environment_checks"]:
            DIRECTORY = begin_attempt(OUTPUT, TASK, MODE, session=SESSION)
            try:
                RESULT = check_environment_one(CONFIG, TASK, MODE, {}, None, AGENT_DIR, DIRECTORY)
            except Exception as exception:
                save_exception(DIRECTORY, TASK, exception)
                RESULT = primary_record(OUTPUT, TASK, MODE)
            print(f"[{INDEX}/{len(TASKS)}] {TASK.instance_id} {MODE}: "
                  f"{RESULT['resolved']} {RESULT.get('outcome', RESULT['state'])}", flush=True)
            if MODE == "gold" and not RESULT["resolved"]:
                print(RESULT.get("error", RESULT.get("error_message", "")), flush=True)
                print(RESULT.get("test_output", "")[-2500:], flush=True)
            ROWS = [
                {"instance_id": task.instance_id, "repo": task.repo,
                 **{mode: primary_record(OUTPUT, task, mode) for mode in ("gold", "empty")}}
                for task in TASKS
            ]
            atomic_json(OUTPUT / "environment_results.json", ROWS)

# %% [markdown]
# ## 7. Audit summary and reusable evidence
# A successful process is distinct from all reference patches passing. Report
# gold failures and empty passes explicitly before authorizing GPU regeneration.

# %%
if __name__ == "__main__":
    SUMMARY = {
        "denominator": len(TASKS),
        "gold_pass": sum(row["gold"]["resolved"] is True for row in ROWS),
        "empty_pass": sum(row["empty"]["resolved"] is True for row in ROWS),
        "gold_fail_ids": [row["instance_id"] for row in ROWS if not row["gold"]["resolved"]],
        "empty_pass_ids": [row["instance_id"] for row in ROWS if row["empty"]["resolved"]],
        "discriminating_ids": [row["instance_id"] for row in ROWS
                               if row["gold"]["resolved"] and not row["empty"]["resolved"]],
        "states": {mode: dict(Counter(row[mode]["state"] for row in ROWS))
                   for mode in ("gold", "empty")},
        "notebook_runtime_seconds": time.perf_counter() - STARTED,
        "execution_finished": True,
    }
    atomic_json(OUTPUT / "environment_summary.json", SUMMARY)
    atomic_json(OUTPUT / "audit_checkpoint_sha256.json", {
        str(path.relative_to(OUTPUT)): sha256_file(path)
        for path in sorted(OUTPUT.rglob("*"))
        if path.is_file() and path.name != "audit_checkpoint_sha256.json"
    })
    print(json.dumps(SUMMARY, indent=2), flush=True)
    shutil.rmtree(Path("/kaggle/working/budget_fit_test_dependencies"))
"""
(EXP / "exp001_budget_fit_baseline_audit.py").write_text(text)
config_path = EXP / "config.yaml"
config = yaml.safe_load(config_path.read_text())
repair = config["runtime"]["evaluation_environment"]
repair["wheel_manifest_sha256"] = hashlib.sha256(
    (EXP / "artifacts/repair_wheelhouse/wheel_manifest.json").read_bytes()
).hexdigest()
tasks = [json.loads(line) for line in (ROOT / "data/raw/tasks.jsonl").read_text().splitlines()]
task = next(task for task in tasks if task["instance_id"] == "rich_3486")
repair["conditional_skip"]["test_patch_sha256"] = hashlib.sha256(
    task["test_patch"].encode()
).hexdigest()
config_path.write_text(yaml.safe_dump(config, allow_unicode=True, sort_keys=False, width=1000))
print("Expanded CPU audit and fixed wheel / conditional-skip hashes")
