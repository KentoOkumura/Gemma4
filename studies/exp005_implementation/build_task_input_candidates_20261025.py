"""Generate candidates without modifying a running or previously sent notebook."""

import ast
import json
import os
from pathlib import Path

import build_experiment as build
import jupytext

EXP = build.DIRECTORY
DEST = EXP / "artifacts/task_input_candidates_20261025"
REPORT = EXP / "artifacts/task_input_validation_repair_20261025.json"
MARKER = "# %% [markdown]\n# ## 5. Setup and input checks"


def candidate(source):
    if "TASK_INPUTS = TaskDependencyInputs(" in source:
        return source
    helpers = build.extract(EXP / "task_dependency_inputs.py")
    assert source.count(MARKER) == 1
    result = source.replace(MARKER, build.code(helpers) + MARKER)
    eager = (
        "    verified_dependency_roots(CONFIG, INPUT_VERIFICATION)\n"
        "    attach_verified_repair_inputs(CONFIG, INPUT_VERIFICATION)\n"
    )
    assert result.count(eager) == 1
    result = result.replace(eager, "")
    before = "    INHERITED_CONTRACTS = {}\n"
    assert result.count(before) == 1
    result = result.replace(
        before,
        "    TASK_INPUTS = TaskDependencyInputs("
        "CONFIG, INPUT, INPUT_MANIFEST, INPUT_VERIFICATION)\n"
        + before,
    )
    before = "            with CorpusTimeBudget(DATA_DEADLINE):\n"
    assert result.count(before) == 1
    result = result.replace(
        before, before + "                TASK_INPUT, TASK_SETTINGS = TASK_INPUTS.stage(TASK)\n"
    )
    before = '                        TASK, INPUT, DIRECTORY, CONFIG["external_data"]\n'
    assert result.count(before) == 1
    result = result.replace(
        before, "                        TASK, TASK_INPUT, DIRECTORY, TASK_SETTINGS\n"
    )
    # Staging is outside the per-task Exception handler: corruption is not a result.
    compile(result, "candidate", "exec")
    return result


def main():
    os.environ["RUFF_CACHE_DIR"] = "/tmp/ruff-cache"
    report = json.loads(REPORT.read_text())
    assert all(build.sha(Path(p)) == value for p, value in report["protected_files"].items())
    DEST.mkdir(parents=True, exist_ok=True)
    current = build.DIRECTORY
    candidates = {}
    try:
        build.DIRECTORY = DEST
        for index in range(1, 6):
            kind = f"data_worker_{index:03d}"
            original = EXP / f"{EXP.name}_{kind}.py"
            build.write_notebook(kind, [candidate(original.read_text())])
            path = DEST / original.name
            notebook = jupytext.read(path)
            jupytext.write(notebook, path.with_suffix(".ipynb"))
            for cell in notebook.cells:
                if cell.cell_type == "code":
                    compile(cell.source, str(path), "exec")
            definitions = {
                node.name: ast.dump(node)
                for node in ast.parse(path.read_text()).body
                if isinstance(node, (ast.FunctionDef, ast.ClassDef))
            }
            for node in ast.parse(original.read_text()).body:
                if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
                    assert definitions[node.name] == ast.dump(node), node.name
            candidates[kind] = {
                "source": str(path),
                "source_sha256": build.sha(path),
                "notebook": str(path.with_suffix(".ipynb")),
                "notebook_sha256": build.sha(path.with_suffix(".ipynb")),
                "original_functions_unchanged": True,
            }
    finally:
        build.DIRECTORY = current
    assert all(build.sha(Path(p)) == value for p, value in report["protected_files"].items())
    report.update(
        candidates=candidates,
        original_sources_configs_packages_and_states_unchanged=True,
        candidate_push_performed=False,
        kaggle_speedup_measured=False,
    )
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(candidates, ensure_ascii=False))


if __name__ == "__main__":
    main()
