"""Prepare one new CPU Notebook without starting or retrying any remote job."""

import ast
import copy
import sys
from pathlib import Path

import jupytext

EXP = Path(__file__).resolve().parents[2] / "experiments/exp005_external_rebench_edit_sft"
sys.path.insert(0, str(EXP))
import run_execution as execution

with execution.execution_lock(execution.ARTIFACTS / "execution.lock"):
    value = execution.config()
    kind = "official_wheels"
    policy = {
        "dataset": "metric/gemma-4-developer-agent-wheelhouse",
        "download_base_url": "https://www.kaggle.com/api/v1/datasets/download/metric/gemma-4-developer-agent-wheelhouse",
        "max_bytes": value["runtime"]["dependency_consolidation_max_bytes"],
        "reserve_bytes": value["external_data"]["dependency_min_disk_free_bytes"],
        "request_timeout_seconds": 120,
    }
    value["runtime"]["official_wheel_preservation"] = policy
    base = copy.deepcopy(value["runtime"]["kaggle"]["deps_merge_001"])
    base.update(
        enable_internet=True,
        kernel_sources=[],
        model_sources=[],
        dataset_sources=[
            policy["dataset"],
            "kentookumura/gemma4-exp001-evaluation-wheels",
        ],
    )
    value["runtime"]["kaggle"][kind] = base
    if kind not in value["experiment"]["notebooks"]:
        value["experiment"]["notebooks"].append(kind)
    execution.write_config(value)
    source = EXP / f"{EXP.name}_{kind}.py"
    notebook = jupytext.read(source)
    executable = "\n".join(cell.source for cell in notebook.cells if cell.cell_type == "code")
    assert ast.dump(ast.parse(source.read_text())) == ast.dump(ast.parse(executable))
    jupytext.write(notebook, source.with_suffix(".ipynb"))
    print({"notebook": kind, "expected_files": len(value["runtime"]["original_wheel_sha256"])})
