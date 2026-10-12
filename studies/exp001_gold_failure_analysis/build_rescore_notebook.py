"""Build a self-contained CPU notebook using the audited verification helpers."""

import ast
from pathlib import Path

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
    "2. Audited environment, inputs, and fixed agent packaging": [
        "utc_now",
        "sha256_file",
        "content_sha",
        "atomic_json",
        "render_agent_files",
        "package_agent",
        "install_offline_wheels",
        "hash_tree",
        "load_public_tasks",
        "dependency_profile_settings",
        "task_dependency_profile",
        "merge_pydantic_junit",
        "repair_sandbox_certificate",
        "prepare_test_environment",
        "conditional_skip_validation",
        "install_conditional_skip_validation",
        "evaluation_source_sha",
        "reuse_environment_audit",
    ],
    "3. Official verifier, independent sandboxes, and saved evidence": [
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
    "# %% [markdown]\n# # exp001: rescore the saved 129 patches on CPU\n"
    "# Keep the original generation and its scores unchanged. This notebook only\n"
    "# verifies those same patches in the environment established by CPU audit v7.\n"
    "# It does not start a model server or repeat gold/empty evaluation.\n\n"
    "# ## Contents\n# 1. Imports\n# 2. Audited environment and input helpers\n"
    "# 3. Official verifier and saved evidence\n# 4. Saved patches and paired summaries\n"
    "# 5. CPU setup\n# 6. Reuse the completed audit and verify patch identity\n"
    "# 7. Rescore all patches\n# 8. Scores, comparisons, and evidence\n\n"
    "# %% [markdown]\n# ## 1. Imports\n\n# %%\n" + imports + "\n\n"
)
for title, names in groups.items():
    text += (
        f"# %% [markdown]\n# ## {title}\n\n# %%\n"
        + "\n\n\n".join(definitions[name] for name in names)
        + "\n\n"
    )
text += """# %% [markdown]
# ## 4. Saved patches and paired comparison helpers
# Bind each patch to its original digest and task. Retain empty patches and old
# timeouts. Separate the generation environment from this verification environment.

# %%
def load_saved_patches(config, tasks):
    settings = config["runtime"]["saved_patch_rescoring"]
    path = Path(settings["input_dir"]) / "saved_patches.json"
    if sha256_file(path) != settings["input_sha256"]:
        raise ValueError("Saved patch input changed")
    payload = json.loads(path.read_text())
    for key in ("source_kernel", "source_kernel_version", "original_results_sha256"):
        if payload[key] != settings[key]:
            raise ValueError("Original generation provenance changed")
    if (
        payload["schema_version"] != 1
        or payload["tasks_sha256"] != config["validation"]["tasks_sha256"]
    ):
        raise ValueError("Saved patch task input changed")
    records = payload["records"]
    if [row["instance_id"] for row in records] != [task.instance_id for task in tasks]:
        raise ValueError("Saved patch order, identity, or count changed")
    for row, task in zip(records, tasks, strict=True):
        if row["repo"] != task.repo:
            raise ValueError("Saved patch repository changed")
        if hashlib.sha256(row["agent_patch"].encode()).hexdigest() != row["agent_patch_sha256"]:
            raise ValueError("Saved patch bytes changed")
        if set(row) != {
            "instance_id", "repo", "agent_patch", "agent_patch_sha256",
            "old_resolved", "old_outcome", "original_result_sha256",
        }:
            raise ValueError("Saved patch input contains unexpected fields")
    return payload


def rescore_one(config, task, patch, agent_dir, directory):
    from swegemma.deduplication import resolve_task_snapshot_paths
    from swegemma.harness.verification import verify_task

    evaluation = make_eval_config(config, {}, None, agent_dir, directory)
    evaluator = make_recording_evaluator(evaluation, config, task)
    snapshot, base, delta = resolve_task_snapshot_paths(
        evaluation.snapshots_dir, task.instance_id, task.repo
    )
    started = time.perf_counter()
    result = run_sync(
        verify_task, evaluator.docker, evaluation, task, snapshot,
        base_snapshot_path=base, patch_path=delta, agent_patch=patch, start_time=started,
    )
    return save_task_result(
        directory, task, result, {"verification_seconds": time.perf_counter() - started}
    )


def rescoring_summary(records, results, audit_summary, elapsed):
    if [r["instance_id"] for r in results] != [r["instance_id"] for r in records]:
        raise ValueError("Rescoring result order or identity changed")
    if not results:
        raise ValueError("Missing rescoring results")
    for original, result in zip(records, results, strict=True):
        if original["agent_patch"] != result["agent_patch"]:
            raise ValueError("Rescoring modified an original patch")
    discriminating = set(audit_summary["discriminating_ids"])
    by_repo = {}
    for row in results:
        group = by_repo.setdefault(row["repo"], {"denominator": 0, "resolved": 0})
        group["denominator"] += 1
        group["resolved"] += row["resolved"] is True
    for group in by_repo.values():
        group["resolution_rate"] = group["resolved"] / group["denominator"]
    resolved = sum(row["resolved"] is True for row in results)
    old_resolved = sum(row["old_resolved"] is True for row in records)
    return {
        "evaluation_kind": "saved_patches_rescored_on_public_tasks",
        "denominator": len(results), "resolved": resolved,
        "resolution_rate": resolved / len(results),
        "original_resolved": old_resolved,
        "original_resolution_rate": old_resolved / len(records),
        "by_repo": by_repo,
        "outcomes": dict(Counter(row.get("outcome", row["state"]) for row in results)),
        "states": dict(Counter(row["state"] for row in results)),
        "transitions": {
            "fail_to_pass": [
                new["instance_id"] for old, new in zip(records, results, strict=True)
                if not old["old_resolved"] and new["resolved"]
            ],
            "pass_to_fail": [
                new["instance_id"] for old, new in zip(records, results, strict=True)
                if old["old_resolved"] and not new["resolved"]
            ],
        },
        "gold_pass_empty_fail": {
            "denominator": len(discriminating),
            "resolved": sum(
                row["resolved"] is True and row["instance_id"] in discriminating for row in results
            ),
        },
        "notebook_runtime_seconds": elapsed,
        "execution_finished": all(row["state"] == "finished" for row in results),
        "model_generation_run": False,
    }


# %% [markdown]
# ## 5. CPU setup and audited dependencies
# Use the pinned Python image, official wheels and isolated test dependencies.
# No GPU, model input, sampling, or agent conversation is used here.

# %%
if __name__ == "__main__":
    if not Path("/kaggle/working").is_dir():
        raise RuntimeError("Full saved-patch rescoring must run on Kaggle")
    CONFIG = yaml.safe_load(Path("config.yaml").read_text())
    OUTPUT = Path(CONFIG["runtime"]["output_dir"])
    OUTPUT.mkdir(parents=True, exist_ok=True)
    SESSION = utc_now()
    STARTED = time.perf_counter()
    VERSIONS = install_offline_wheels(CONFIG)
    prepare_test_environment(CONFIG, OUTPUT)
    TASKS = load_public_tasks(CONFIG)
    AGENT_DIR, ZIP_PATH = package_agent(CONFIG, OUTPUT)

# %% [markdown]
# ## 6. Verify inputs and reuse the completed CPU audit
# Compare all environment policy fields, official verifier and package hashes,
# task order, snapshot contents and exact patch bytes before any rescoring.

# %%
if __name__ == "__main__":
    AUDIT_SUMMARY = reuse_environment_audit(CONFIG, OUTPUT, TASKS)
    if AUDIT_SUMMARY["gold_pass"] != len(TASKS):
        raise ValueError("Reference patch audit is not fully passing")
    PATCH_INPUT = load_saved_patches(CONFIG, TASKS)
    atomic_json(OUTPUT / "rescoring_manifest.json", {
        "tasks_sha256": CONFIG["validation"]["tasks_sha256"],
        "task_ids": [task.instance_id for task in TASKS],
        "patch_input_sha256": CONFIG["runtime"]["saved_patch_rescoring"]["input_sha256"],
        "original_generation": {
            key: value for key, value in PATCH_INPUT.items() if key != "records"
        },
        "audit_sha256": CONFIG["runtime"]["evaluation_environment"]["audit_sha256"],
        "repair_source_sha256": evaluation_source_sha(),
        "source_sha256": sha256_file("exp001_budget_fit_baseline_rescore.py"),
        "config_sha256": sha256_file("config.yaml"),
        "python": platform.python_version(), "official_versions": VERSIONS,
        "model_generation_run": False,
    })

# %% [markdown]
# ## 7. Rescore all 129 original patches in independent fresh sandboxes
# Keep failed, empty and timed-out original attempts in the denominator. Persist
# the original patch before verification, and save the first result after each task.

# %%
if __name__ == "__main__":
    for INDEX, (TASK, ORIGINAL) in enumerate(
        zip(TASKS, PATCH_INPUT["records"], strict=True), start=1
    ):
        DIRECTORY = begin_attempt(OUTPUT, TASK, "agent", session=SESSION)
        (DIRECTORY / "agent.patch").write_text(ORIGINAL["agent_patch"])
        atomic_json(
            DIRECTORY / "original_generation.json",
            {key: value for key, value in ORIGINAL.items() if key != "agent_patch"},
        )
        try:
            RESULT = rescore_one(CONFIG, TASK, ORIGINAL["agent_patch"], AGENT_DIR, DIRECTORY)
        except Exception as exception:
            save_exception(DIRECTORY, TASK, exception)
            RESULT = primary_record(OUTPUT, TASK)
        print(
            f"[{INDEX}/{len(TASKS)}] {TASK.instance_id}: {RESULT['resolved']} "
            f"{RESULT.get('outcome', RESULT['state'])}", flush=True,
        )
        RESULTS = [primary_record(OUTPUT, task) for task in TASKS[:INDEX]]
        atomic_json(OUTPUT / "rescoring_task_results.json", RESULTS)

# %% [markdown]
# ## 8. Public scores, paired comparison and exact execution evidence
# This measures the saved answers with repaired verification. It does not measure
# newly generated answers, cross validation, or the hidden leaderboard score.

# %%
if __name__ == "__main__":
    SUMMARY = rescoring_summary(
        PATCH_INPUT["records"], RESULTS, AUDIT_SUMMARY, time.perf_counter() - STARTED
    )
    atomic_json(OUTPUT / "rescoring_summary.json", SUMMARY)
    atomic_json(OUTPUT / "checkpoint_sha256.json", {
        str(path.relative_to(OUTPUT)): sha256_file(path)
        for path in sorted(OUTPUT.rglob("*"))
        if path.is_file() and path.name != "checkpoint_sha256.json"
    })
    print(json.dumps(SUMMARY, indent=2), flush=True)
    shutil.rmtree(Path("/kaggle/working/budget_fit_test_dependencies"))
"""
(EXP / "exp001_budget_fit_baseline_rescore.py").write_text(text)
print("Built self-contained CPU saved-patch rescoring notebook")
