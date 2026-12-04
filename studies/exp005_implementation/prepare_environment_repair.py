"""Build two self-contained CPU jobs: connected preparation, then offline verification."""
import ast
import copy
import hashlib
import json
import sys
from pathlib import Path

import jupytext
from build_experiment import DIRECTORY as EXP, PARENT, code, extract, markdown, write_notebook

sys.path.insert(0, str(EXP))
import run_execution as execution
from environment_repair import repair_digest


def helpers(path, names):
    source = extract(path, names)
    return "\n".join(
        line for line in source.splitlines()
        if not line.startswith("from prepare_external_dependencies import ")
    )


with execution.execution_lock(execution.ARTIFACTS / "execution.lock"):
    value = execution.config()
    state = json.loads((execution.ARTIFACTS / "teacher_preparation_state.json").read_text())
    assert state["data"]["version"] == 3 and state["data"]["phase"] == "blocked"
    issues = [
        "databricks__dbt-databricks-935",
        "tox-dev__sphinx-autodoc-typehints-474",
        "meltano__sdk-1881",
        "qiskit__qiskit-terra-5662",
    ]
    inputs = execution.ARTIFACTS / "external_inputs"
    with (inputs / "tasks.jsonl").open() as stream:
        tasks = {t["instance_id"]: t for t in map(json.loads, stream) if t["instance_id"] in issues}
    assert set(tasks) == set(issues)
    source = json.loads((inputs / "input_manifest.json").read_text())
    with (inputs / "tasks.jsonl").open("rb") as stream:
        task_sha = hashlib.file_digest(stream, "sha256").hexdigest()
    assert task_sha == source["files"]["tasks.jsonl"]
    saved_plan = json.loads((execution.ARTIFACTS / "dependency_consolidation_plan.json").read_text())
    part = next(
        p for p in saved_plan["source_parts"]
        if p["kernel"].endswith("deps-saved-004")
    )
    raw = Path(part["manifest_path"]).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == part["manifest_sha256"]
    original = json.loads(raw)
    assert all(f"dependency_receipts/{issue}.json" in original["files"] for issue in issues)
    relative = "assets/environment_repair_tasks.json"
    task_path = EXP / relative
    task_path.parent.mkdir(exist_ok=True)
    task_path.write_text(json.dumps([tasks[i] for i in issues], indent=2) + "\n")
    plan = {
        "task_ids": issues,
        "tasks_path": relative,
        "selected_tasks_sha256": hashlib.sha256(task_path.read_bytes()).hexdigest(),
        "tasks_file_sha256": task_sha,
        "source_kernel": part["kernel"],
        "source_manifest_sha256": part["manifest_sha256"],
        "historical_preparation_source_sha256": original["preparation_source_sha256"],
        "next_preparation_source_sha256": value["external_data"]["dependency_preparation_next_source_sha256"],
        "python_version": "3.10",
        "purpose": "Verify repaired installation and grading on failed real tasks before full teacher generation",
        "online_preparation_kind": "env_prepare",
        "offline_verification_kind": "env_verify",
        "repair_helper_sha256": hashlib.sha256((EXP / "environment_repair.py").read_bytes()).hexdigest(),
        "installed_version_policy": "Report changes from the historical receipt; do not treat them as model improvements",
    }
    plan["plan_sha256"] = repair_digest(plan)
    value["external_data"]["environment_repair"] = plan
    value["external_data"].setdefault("environment_repair_validation", {})
    base = copy.deepcopy(value["runtime"]["kaggle"]["official_wheels"])
    for kind, internet, kernels in [
        ("env_prepare", True, [part["kernel"]]),
        ("env_verify", False, [
            "kentookumura/exp005-external-rebench-edit-sft-env-prepare",
            "kentookumura/exp005-external-rebench-edit-sft-official-wheels",
        ]),
    ]:
        policy = {**copy.deepcopy(base), "enable_gpu": False, "enable_internet": internet,
                  "machine_shape": None, "dataset_sources": [], "model_sources": [],
                  "kernel_sources": kernels, "include_experiment_sources": False,
                  "bootstrap_files": ["config.yaml", relative]}
        value["runtime"]["kaggle"][kind] = policy
        if kind not in value["experiment"]["notebooks"]:
            value["experiment"]["notebooks"].append(kind)
    execution.write_config(value)
    execution.save(execution.ARTIFACTS / "environment_repair_plan_20261020.json", plan)

imports = code("""from __future__ import annotations
import copy
import json
import os
import shutil
import sys
import time
import traceback
from pathlib import Path
import yaml""")
basic = code(extract(EXP / "data_pipeline.py", ["file_sha", "save_json"]))
repair = code(helpers(EXP / "environment_repair.py", [
    "stage_repair_sources", "prepare_repair_task", "seal_repair_output"
]))
write_notebook("env_prepare", [
    markdown("# exp005: repair dependencies for four failed tasks",
             "Keep original snapshots and install commands. Record new wheel versions separately."),
    markdown("## Contents", "1. Imports\n2. Pinned input checks\n3. Task dependency preparation\n"
             "4. Run one attempt per task\n5. Verify and save all output files"),
    markdown("## 1. Imports"), imports,
    markdown("## 2. Pinned input checks"), basic,
    code(extract(EXP / "environment.py", ["install_task_offline", "restore_snapshot"])),
    markdown("## 3. Task dependency preparation"),
    code(extract(EXP / "prepare_external_dependencies.py", ["prepare_one"])), repair,
    markdown("## 4. Run one attempt per task"), code("""
if __name__ == "__main__":
    if not Path("/kaggle/working").is_dir():
        raise RuntimeError("Dependency preparation must run on Kaggle")
    CONFIG = yaml.safe_load(Path("config.yaml").read_text())
    PLAN = CONFIG["external_data"]["environment_repair"]
    OUTPUT = Path("artifacts/environment_repair").resolve()
    SETTINGS = CONFIG["external_data"]
    DEADLINE = time.monotonic() + CONFIG["runtime"]["notebook_time_limit_hours"] * 3600 - SETTINGS["dependency_deadline_margin_seconds"]
    os.environ.update(
        PYTHONDONTWRITEBYTECODE="1", PIP_NO_CACHE_DIR="1",
        EXP005_DEPENDENCY_MIN_FREE_BYTES=str(SETTINGS["dependency_min_disk_free_bytes"]),
        EXP005_DEPENDENCY_DISK_PATH="/kaggle/working",
        EXP005_DEPENDENCY_CAPACITY_POLL_SECONDS=str(SETTINGS["dependency_capacity_poll_seconds"]),
    )
    print(json.dumps({"stage": "repair_preparation_started", "plan_sha256": PLAN["plan_sha256"],
                      "task_ids": PLAN["task_ids"], "internet_enabled": True}), flush=True)
    stage_repair_sources(PLAN, "/kaggle/input", OUTPUT)
    RECEIPTS = []
    for TASK in repair_tasks(PLAN):
        if time.monotonic() >= DEADLINE:
            raise RuntimeError("Repair deadline reached; no implicit retry")
        if shutil.disk_usage(OUTPUT).free < SETTINGS["dependency_start_min_free_bytes"]:
            raise RuntimeError("Insufficient disk for the next task")
        RECEIPTS.append(prepare_repair_task(TASK, CONFIG, OUTPUT, DEADLINE))
"""),
    markdown("## 5. Verify and save all output files"), code("""
if __name__ == "__main__":
    MANIFEST = seal_repair_output(OUTPUT, PLAN, RECEIPTS)
    print(json.dumps({"stage": "repair_preparation_complete",
                      "ready": len(MANIFEST["ready_tasks"]), "total": len(PLAN["task_ids"])}), flush=True)
"""),
])
write_notebook("env_verify", [
    markdown("# exp005: verify repaired real tasks without internet",
             "No model inference or training. Compare unchanged empty/gold test acceptance."),
    markdown("## Contents", "1. Imports\n2. Pinned inputs and grading environment\n"
             "3. Offline runtime setup\n4. Empty and gold verification\n5. Save diagnostics"),
    markdown("## 1. Imports"), imports,
    markdown("## 2. Pinned inputs and grading environment"), basic,
    code(helpers(EXP / "environment_repair.py", ["repair_tasks", "verify_repair_input"])),
    code(extract(EXP / "environment.py", ["ExternalEnvironment"])),
    code(extract(EXP / "offline_wheels.py", ["prepare_official_wheel_input"])),
    code(extract(PARENT / f"{PARENT.name}_inference.py", ["install_offline_wheels"])),
    markdown("## 3. Offline runtime setup"), code("""
if __name__ == "__main__":
    if not Path("/kaggle/working").is_dir():
        raise RuntimeError("Real task verification must run on Kaggle")
    CONFIG = yaml.safe_load(Path("config.yaml").read_text())
    PLAN = CONFIG["external_data"]["environment_repair"]
    EXPECTED = CONFIG["external_data"]["environment_repair_validation"]["prepared_manifest_sha256"]
    INPUT, MANIFEST = verify_repair_input("/kaggle/input", EXPECTED, PLAN)
    prepare_official_wheel_input(CONFIG)
    install_offline_wheels(CONFIG)
    SETTINGS = copy.deepcopy(CONFIG["external_data"])
    SETTINGS["dependency_dirs"] = [str(INPUT)]
    OUTPUT = Path("artifacts/environment_verification").resolve()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    print(json.dumps({"stage": "repair_verification_started", "plan_sha256": PLAN["plan_sha256"],
                      "prepared_manifest_sha256": EXPECTED, "internet_enabled": False}), flush=True)
    RESULTS = []
"""),
    markdown("## 4. Empty and gold verification"), code("""
if __name__ == "__main__":
    for TASK in repair_tasks(PLAN):
        AUDIT = {"instance_id": TASK["instance_id"], "environment_verified": False}
        ENVIRONMENT = None
        try:
            ENVIRONMENT = ExternalEnvironment(TASK, INPUT, OUTPUT / TASK["instance_id"], SETTINGS)
            # verify creates and installs each patched grading source independently.
            AUDIT["empty"] = ENVIRONMENT.verify("", "empty")
            AUDIT["gold"] = ENVIRONMENT.verify(TASK["patch"], "gold")
            AUDIT["environment_verified"] = (
                AUDIT["empty"]["fail_to_pass_all_failed"] and AUDIT["gold"]["resolved"])
            if not AUDIT["environment_verified"]:
                AUDIT["reason"] = "empty_or_gold_environment_check_failed"
        except Exception as ERROR:
            AUDIT.update(reason=str(ERROR), traceback=traceback.format_exc())
        finally:
            if ENVIRONMENT is not None:
                ENVIRONMENT.close()
        save_json(OUTPUT / TASK["instance_id"] / "audit.json", AUDIT)
        RESULTS.append(AUDIT)
        print(json.dumps({"stage": "repair_verification_result", **AUDIT}), flush=True)
"""),
    markdown("## 5. Save diagnostics"), code("""
if __name__ == "__main__":
    save_json(OUTPUT / "summary.json", {
        "plan_sha256": PLAN["plan_sha256"], "prepared_manifest_sha256": EXPECTED,
        "internet_enabled": False, "tasks": RESULTS,
        "environment_verified": sum(row["environment_verified"] for row in RESULTS),
        "model_training_or_comparison": False,
    })
    FILES = {str(p.relative_to(OUTPUT)): file_sha(p) for p in OUTPUT.rglob("*") if p.is_file()}
    save_json(OUTPUT / "input_manifest.json", {"files": FILES, "plan_sha256": PLAN["plan_sha256"]})
    print(json.dumps({"stage": "repair_verification_complete", "tasks": len(RESULTS),
                      "environment_verified": sum(r["environment_verified"] for r in RESULTS)}), flush=True)
"""),
])
for kind in ("env_prepare", "env_verify"):
    path = EXP / f"{EXP.name}_{kind}.py"
    notebook = jupytext.read(path)
    executable = "\n".join(cell.source for cell in notebook.cells if cell.cell_type == "code")
    assert ast.dump(ast.parse(path.read_text())) == ast.dump(ast.parse(executable))
    jupytext.write(notebook, path.with_suffix(".ipynb"))
print(json.dumps({"plan_sha256": plan["plan_sha256"], "tasks": issues}))
