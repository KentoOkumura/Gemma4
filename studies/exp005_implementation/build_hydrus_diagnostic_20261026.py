"""Freeze a two-task diagnostic; no task acceptance or worker packages change."""

# ruff: noqa: I001
import ast
import copy
import json

import jupytext
import yaml

import build_experiment as build
import run_corpus_four_20261025 as run
from data_pipeline import file_sha

EXP, ART, ROOT = run.EXP, run.ART, run.old.chain.repair.execution.ROOT
KIND = "hydrus_diagnostic"
execution = run.old.chain.repair.execution


def main():
    assert not (EXP / f"{EXP.name}_{KIND}.py").exists()
    config = execution.config()
    worker = EXP / f"{EXP.name}_data_worker_005.py"
    runtime = copy.deepcopy(config["runtime"]["kaggle"]["data_worker_005"])
    original_asset = ROOT / next(
        v["source"]
        for v in runtime["bootstrap_dependency_files"]
        if v["destination"] == "config.yaml"
    )
    frozen = yaml.safe_load(original_asset.read_text())
    frozen["hydrus_diagnostic"] = {
        "task_ids": ["http-apis__hydrus-590", "http-apis__hydrus-591"],
        "worker005_source_sha256": file_sha(worker),
        "worker005_config_sha256": file_sha(original_asset),
        "telemetry_interval_seconds": 5,
        "purpose": (
            "Reproduce empty/gold tests with unchanged task inputs, commands and acceptance."
        ),
    }
    runtime.update(
        kernel_id="kentookumura/exp005-hydrus-diagnostic",
        model_sources=[],
        dataset_sources=[],
        bootstrap_files=[],
        include_experiment_sources=False,
    )
    asset = EXP / "assets/hydrus_diagnostic_config_20261026.yaml"
    runtime["bootstrap_dependency_files"] = [
        {"source": str(asset.relative_to(ROOT)), "destination": "config.yaml"}
    ]
    # Notebook inputs and immutable task dependency hashes remain those of worker005 v9.
    config["runtime"]["kaggle"][KIND] = runtime
    config["experiment"]["notebooks"].append(KIND)
    asset.write_text(yaml.safe_dump(frozen, sort_keys=False, allow_unicode=True))
    functions = build.extract(
        worker,
        [
            "InputVerification",
            "external_input_view",
            "verify_input_manifest",
            "TaskDependencyInputs",
            "ExternalEnvironment",
            "prepare_official_wheel_input",
            "install_offline_wheels",
            "save_json",
            "file_sha",
        ],
    )
    # Keep worker definitions verbatim; add passive logging only.
    source = (
        "# %% [markdown]\n# # Hydrus cancellation diagnosis\n"
        "# Reproduce only tasks 590 and 591; no teacher generation.\n\n"
        "# %%\nfrom __future__ import annotations\n" + functions
    )
    source += "\n# %% [markdown]\n# ## Passive resource and command observations\n\n# %%\n"
    source += build.extract(EXP / "hydrus_diagnostic.py")
    source += """

# %% [markdown]
# ## Verify fixed inputs and reproduce the original environment checks

# %%
if __name__ == "__main__":
    if not Path("/kaggle/working").is_dir():
        raise RuntimeError("Hydrus replay must run on Kaggle")
    DATA_STARTED = time.monotonic()
    CONFIG = yaml.safe_load(Path("config.yaml").read_text())
    PLAN = CONFIG["hydrus_diagnostic"]
    OUTPUT = Path("artifacts/hydrus_diagnostic")
    OUTPUT.mkdir(parents=True, exist_ok=True)
    ORIGINAL_COMMAND = run_task_command
    def run_task_command(argv, *, timeout, **kwargs):
        return diagnostic_command(ORIGINAL_COMMAND, OUTPUT, argv, timeout=timeout, **kwargs)
    PROOF = {"plan": PLAN, "tasks": {}, "teacher_generation_started": False}
    with DiagnosticTelemetry(OUTPUT, PLAN["telemetry_interval_seconds"]):
        prepare_official_wheel_input(CONFIG)
        install_offline_wheels(CONFIG)
        VERIFICATION = InputVerification(CONFIG)
        INPUT = external_input_view(CONFIG, VERIFICATION)
        MANIFEST = verify_input_manifest(INPUT, CONFIG["external_data"]["revision"], VERIFICATION)
        ROWS = [json.loads(line) for line in (INPUT / "tasks.jsonl").read_text().splitlines()]
        TASKS = {task["instance_id"]: task for task in ROWS
                 if task["instance_id"] in PLAN["task_ids"]}
        if set(TASKS) != set(PLAN["task_ids"]):
            raise ValueError("diagnostic_task_missing")
        INPUTS = TaskDependencyInputs(CONFIG, INPUT, MANIFEST, VERIFICATION)
        for ISSUE in PLAN["task_ids"]:
            TASK = TASKS[ISSUE]
            ROW = {"instance_id": ISSUE, "base_commit": TASK["base_commit"],
                   "test_command": TASK["install_config"]["test_cmd"]}
            PROOF["tasks"][ISSUE] = ROW
            ENVIRONMENT = None
            STARTED = time.monotonic()
            try:
                TASK_INPUT, SETTINGS = INPUTS.stage(TASK)
                ENVIRONMENT = ExternalEnvironment(TASK, TASK_INPUT, OUTPUT / ISSUE, SETTINGS)
                ENVIRONMENT.install()
                for LABEL, PATCH in (("empty", ""), ("gold", TASK["patch"])):
                    ROW[LABEL] = ENVIRONMENT.verify(PATCH, LABEL)
                    save_json(OUTPUT / "diagnostic.json", PROOF)
                    print(json.dumps({"stage": "diagnostic_test_complete",
                                      "instance_id": ISSUE, "label": LABEL,
                                      "result": ROW[LABEL]}), flush=True)
            except Exception as ERROR:
                ROW.update(error=str(ERROR), traceback=traceback.format_exc())
            finally:
                if ENVIRONMENT is not None:
                    ENVIRONMENT.close()
                ROW["elapsed_seconds"] = time.monotonic() - STARTED
                save_json(OUTPUT / "diagnostic.json", PROOF)
                print(json.dumps({"stage": "diagnostic_task_complete", **ROW}), flush=True)

# %% [markdown]
# ## Save diagnostic receipt

# %%
if __name__ == "__main__":
    PROOF["finished"] = True
    PROOF["files"] = {str(p.relative_to(OUTPUT)): file_sha(p) for p in OUTPUT.rglob("*")
                      if p.is_file() and p.name != "diagnostic.json"}
    save_json(OUTPUT / "diagnostic.json", PROOF)
    print(json.dumps({"stage": "diagnostic_complete", "tasks": list(PROOF["tasks"])}), flush=True)
"""
    # Avoid duplicate definitions being discarded by the notebook builder: retain the
    # original function under a private name and instrument calls through its global name.
    source = source.replace(
        'def run_task_command(argv, *, timeout, **kwargs):\n    """A timed-out',
        'def original_task_command(argv, *, timeout, **kwargs):\n    """A timed-out',
        1,
    )
    source = source.replace(
        "ORIGINAL_COMMAND = run_task_command", "ORIGINAL_COMMAND = original_task_command"
    )
    build.write_notebook(KIND, [source])
    path = EXP / f"{EXP.name}_{KIND}.py"
    jupytext.write(jupytext.read(path), path.with_suffix(".ipynb"))
    # Compile only; never execute the task locally.
    compile(path.read_text(), str(path), "exec")
    assert all(
        not isinstance(node, ast.ImportFrom)
        or node.module not in {"environment", "task_dependency_inputs"}
        for node in ast.parse(path.read_text()).body
    )
    execution.write_config(config)
    execution.save(
        ART / "hydrus_diagnostic_preparation_20261026.json",
        {
            "plan": frozen["hydrus_diagnostic"],
            "source_sha256": file_sha(path),
            "config_sha256": file_sha(asset),
            "runtime": runtime,
        },
    )
    print(
        json.dumps(
            {
                "kind": KIND,
                "source_bytes": path.stat().st_size,
                "task_ids": frozen["hydrus_diagnostic"]["task_ids"],
            }
        )
    )


if __name__ == "__main__":
    main()
