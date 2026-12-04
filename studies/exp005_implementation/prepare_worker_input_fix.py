"""Audit saved receipts and rebuild worker source; never run task preparation locally."""

import importlib
import json
import sys

import jupytext
from build_experiment import DIRECTORY, build_dependencies

sys.path.insert(0, str(DIRECTORY))
execution = importlib.import_module("run_execution")
inputs = importlib.import_module("worker_inputs")

with execution.execution_lock(execution.ARTIFACTS / "execution.lock"):
    value = execution.config()
    value["runtime"]["kaggle_max_data_sources"] = 50
    state = json.loads((execution.ARTIFACTS / "dependency_parallel_state.json").read_text())
    audit = {}
    for kind, worker in state["workers"].items():
        plan = inputs.build_worker_input_plan(
            value, kind, worker, execution.ARTIFACTS / "kaggle_metadata"
        )
        audit[kind] = plan
        build_dependencies(kind)
        source = DIRECTORY / f"{DIRECTORY.name}_{kind}.py"
        notebook = jupytext.read(source)
        jupytext.write(notebook, source.with_suffix(".ipynb"))
        assert jupytext.writes(jupytext.read(source.with_suffix(".ipynb")), fmt="py:percent") == (
            jupytext.writes(notebook, fmt="py:percent")
        )
    execution.save(execution.ARTIFACTS / "worker_input_scope_audit_20261018.json", audit)
    execution.write_config(value)
print(
    json.dumps(
        {
            kind: {
                "saved_issues": plan["processed_issues"],
                "receipt_count": plan["verified_receipt_count"],
                "kernel_sources": len(plan["kernel_sources"]),
            }
            for kind, plan in audit.items()
        },
        indent=2,
    )
)
