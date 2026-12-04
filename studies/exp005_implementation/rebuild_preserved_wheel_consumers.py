"""Refresh only the wheel resolver embedded in its three consumer notebooks."""

import ast
import hashlib
import json
import sys
from pathlib import Path

import jupytext

EXP = Path(__file__).resolve().parents[2] / "experiments/exp005_external_rebench_edit_sft"
sys.path.insert(0, str(EXP))
import run_execution as execution  # noqa: E402


def function(source, name):
    return next(
        node for node in ast.parse(source).body
        if isinstance(node, ast.FunctionDef) and node.name == name
    )


with execution.execution_lock(execution.ARTIFACTS / "execution.lock"):
    protected = [
        EXP / "config.yaml",
        EXP / f"{EXP.name}_env_prepare.py",
        EXP / f"{EXP.name}_env_prepare.ipynb",
        execution.ARTIFACTS / "environment_repair_run_20261020.json",
        execution.ARTIFACTS / "teacher_preparation_state.json",
    ]
    before = {path: path.read_bytes() for path in protected}
    helper = (EXP / "offline_wheels.py").read_text()
    name = "prepare_official_wheel_input"
    replacement = ast.get_source_segment(helper, function(helper, name))
    result = {}
    for kind in ("data", "inference", "env_verify"):
        path = EXP / f"{EXP.name}_{kind}.py"
        source = path.read_text()
        installer = ast.dump(function(source, "install_offline_wheels"))
        node = function(source, name)
        lines = source.splitlines(keepends=True)
        lines[node.lineno - 1:node.end_lineno] = [replacement + "\n"]
        updated = "".join(lines)
        assert ast.dump(function(updated, "install_offline_wheels")) == installer
        path.write_text(updated)
        notebook = jupytext.read(path)
        jupytext.write(notebook, path.with_suffix(".ipynb"))
        executable = "\n".join(
            cell.source for cell in notebook.cells if cell.cell_type == "code"
        )
        assert ast.dump(ast.parse(executable)) == ast.dump(ast.parse(updated))
        result[kind] = hashlib.sha256(path.read_bytes()).hexdigest()
    assert all(path.read_bytes() == content for path, content in before.items())
    print(json.dumps(result))
