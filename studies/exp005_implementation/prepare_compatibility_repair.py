"""Build a separate two-task repair plan; keep completed jobs and their inputs intact."""

import ast
import copy
import hashlib
import json
import os
import sys
from pathlib import Path

import jupytext
import yaml
from build_experiment import DIRECTORY as EXP, code, extract, markdown, write_notebook

sys.path.insert(0, str(EXP))
import run_execution as execution
from environment_repair import repair_digest

os.environ["RUFF_CACHE_DIR"] = "/tmp/ruff-cache"
ART = EXP / "artifacts"
POLICIES = {
    "tox-dev__sphinx-autodoc-typehints-474": {
        "base_commit": "c8be42f9036fd87219fbd56d00689cd372f2465a",
        "requirements": ["pytest==8.4.2"],
        "reason": "Original pytest_ignore_collect(path, config) requires the pre-9 hook API.",
        "source": "https://docs.pytest.org/en/stable/deprecations.html#py-path-local-arguments-for-hooks-replaced-with-pathlib-path",
    },
    "qiskit__qiskit-terra-5662": {
        "base_commit": "3accb1bbbd11d3af1e92893f68493fc9fb3c5717",
        "requirements": ["numpy==1.26.4"],
        "reason": "Original test calls numpy.product, removed in NumPy 2.",
        "source": "https://numpy.org/doc/stable/numpy_2_0_migration_guide.html",
    },
}
TEST_RUNTIME = {
    "tox-dev__sphinx-autodoc-typehints-474": {
        "base_commit": POLICIES["tox-dev__sphinx-autodoc-typehints-474"]["base_commit"],
        "authorization": "2026-10-20 user: Sphinxも修復する",
        "inventory": {
            "url": "https://docs.python.org/3.10/objects.inv",
            "project": "Python",
            "cache_key": "python3.10/objects.inv",
            "raw_file": "test_inputs/tox-dev__sphinx-autodoc-typehints-474/objects.inv",
            "json_file": "test_inputs/tox-dev__sphinx-autodoc-typehints-474/objects.inv.json",
        },
    },
}
EXCLUSIONS = {
    "databricks__dbt-databricks-935": {
        "base_commit": "4b1d2d99b027ec3d88e8ef6ab5e89ba7a83fb15b",
        "reason": "databricks_connection_required_by_original_test_command",
        "evidence": "artifacts/env_verify_v2_assessment_20261020.json",
        "evidence_sha256": hashlib.sha256(
            (ART / "env_verify_v2_assessment_20261020.json").read_bytes()
        ).hexdigest(),
        "policy": "Exclude before model comparison; retain full test command and acceptance.",
    }
}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def replace_definitions(source, replacements):
    lines = source.splitlines(keepends=True)
    tree = ast.parse(source)
    for node in reversed(tree.body):
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and node.name in replacements:
            lines[node.lineno - 1:node.end_lineno] = [replacements.pop(node.name) + "\n"]
    return "".join(lines), list(replacements.values())


def definitions(path, names):
    source = extract(path, names)
    return {
        node.name: ast.get_source_segment(source, node)
        for node in ast.parse(source).body
        if isinstance(node, (ast.FunctionDef, ast.ClassDef))
    }


with execution.execution_lock(ART / "execution.lock"):
    protected = {
        name: sha(ART / name) for name in (
            "teacher_preparation_state.json", "dependency_parallel_state.json",
            "environment_repair_run_20261020.json",
        )
    }
    config = execution.config()
    assert json.loads((ART / "teacher_preparation_state.json").read_text())["data"]["phase"] == "blocked"
    config["external_data"]["dependency_compatibility"] = POLICIES
    config["external_data"]["environment_exclusions"] = EXCLUSIONS
    config["external_data"]["task_test_runtime"] = TEST_RUNTIME
    config["external_data"]["test_inventory_download_timeout_seconds"] = 30
    config["external_data"]["test_inventory_max_download_bytes"] = 2_000_000
    next_sha = hashlib.sha256(b"\n".join(
        (EXP / name).read_bytes() for name in ("prepare_external_dependencies.py", "environment.py")
    )).hexdigest()
    config["external_data"]["dependency_preparation_next_source_sha256"] = next_sha
    previous = config["external_data"]["environment_repair"]
    tasks = json.loads((EXP / previous["tasks_path"]).read_text())
    selected = [task for task in tasks if task["instance_id"] in POLICIES]
    assert len(selected) == 2
    asset = EXP / "assets/environment_compatibility_tasks.json"
    asset.write_text(json.dumps(selected, indent=2) + "\n")
    plan = copy.deepcopy(previous)
    plan.update(
        task_ids=[task["instance_id"] for task in selected],
        tasks_path=str(asset.relative_to(EXP)),
        selected_tasks_sha256=sha(asset),
        next_preparation_source_sha256=next_sha,
        repair_helper_sha256=sha(EXP / "environment_repair.py"),
        purpose="Verify only two task-specific dependency repairs with unchanged test acceptance.",
        online_preparation_kind="env_compat_prepare",
        offline_verification_kind="env_compat_verify",
        previous_plan_sha256=previous["plan_sha256"],
        dependency_compatibility=POLICIES,
        excluded_tasks=EXCLUSIONS,
        unresolved_decisions=[],
        task_test_runtime=TEST_RUNTIME,
        retained_verified_tasks={
            "meltano__sdk-1881": {
                "kernel": "kentookumura/exp005-external-rebench-edit-sft-env-verify",
                "version": 2,
                "manifest_sha256": "e2bece06d9e1894a95c9d21a7fdcb85adf9b547dbba62499f4483a19d4d8c1dd",
            }
        },
    )
    plan.pop("plan_sha256", None)
    plan["plan_sha256"] = repair_digest(plan)
    config["external_data"]["environment_compatibility_repair"] = plan
    config["external_data"]["environment_compatibility_validation"] = {
        "prepared_manifest_sha256": None,
        "policy": "Set only after the new preparation output has been verified.",
    }
    for suffix in ("prepare", "verify"):
        old, new = "env_" + suffix, "env_compat_" + suffix
        policy = copy.deepcopy(config["runtime"]["kaggle"][old])
        policy["kernel_id"] = "kentookumura/exp005-env-compat-" + suffix
        policy["bootstrap_files"] = ["config.yaml", plan["tasks_path"]]
        if suffix == "verify":
            policy["kernel_sources"] = [
                "kentookumura/exp005-env-compat-prepare",
                "kentookumura/exp005-external-rebench-edit-sft-official-wheels",
            ]
        config["runtime"]["kaggle"][new] = policy
        if new not in config["experiment"]["notebooks"]:
            config["experiment"]["notebooks"].append(new)
    execution.write_config(config)
    execution.save(ART / "environment_compatibility_plan_20261020.json", plan)

    for suffix in ("prepare", "verify"):
        old, new = "env_" + suffix, "env_compat_" + suffix
        source = (EXP / f"{EXP.name}_{old}.py").read_text()
        source = source.replace(
            "from __future__ import annotations",
            "from __future__ import annotations\nimport hashlib\nimport urllib.request", 1,
        )
        source = source.replace('["environment_repair"]', '["environment_compatibility_repair"]')
        source = source.replace('["environment_repair_validation"]', '["environment_compatibility_validation"]')
        source = source.replace(
            "prepare_repair_task(TASK, CONFIG, OUTPUT, DEADLINE)",
            "prepare_repair_task(TASK, CONFIG, OUTPUT, DEADLINE, plan=PLAN)",
        )
        source = source.replace(
            'PLAN = CONFIG["external_data"]["environment_compatibility_repair"]',
            'PLAN = CONFIG["external_data"]["environment_compatibility_repair"]\n'
            '    if PLAN.get("unresolved_decisions"):\n'
            '        raise RuntimeError("Compatibility plan awaits a user decision before execution")',
        )
        source = source.replace("four failed tasks", "two tasks with dependency compatibility failures")
        names = ["install_task_offline", "restore_snapshot", "task_test_runtime"] if suffix == "prepare" else ["ExternalEnvironment"]
        updated = definitions(EXP / "environment.py", names)
        if suffix == "prepare":
            updated.update(definitions(EXP / "prepare_external_dependencies.py", ["prepare_one"]))
            updated.update(definitions(EXP / "environment_repair.py", [
                "stage_repair_sources", "prepare_repair_task", "seal_repair_output",
            ]))
        source, added = replace_definitions(source, updated)
        # New definitions must be above the first execution cell, not appended after it.
        first_run = source.index('if __name__ == "__main__":')
        source = source[:first_run] + "\n\n".join(added) + "\n\n" + source[first_run:]
        write_notebook(new, [source])
        path = EXP / f"{EXP.name}_{new}.py"
        notebook = jupytext.read(path)
        executable = "\n".join(cell.source for cell in notebook.cells if cell.cell_type == "code")
        assert ast.dump(ast.parse(path.read_text())) == ast.dump(ast.parse(executable))
        jupytext.write(notebook, path.with_suffix(".ipynb"))
    assert protected == {name: sha(ART / name) for name in protected}
    execution.save(ART / "compatibility_preparation_local_20261020.json", {
        "plan_sha256": plan["plan_sha256"], "protected_state_sha256": protected,
        "kaggle_push_performed": False, "task_count": 2,
        "excluded_task_count": 1, "retained_verified_task_count": 1,
    })
    print(json.dumps({"plan_sha256": plan["plan_sha256"], "kaggle_push_performed": False}))
