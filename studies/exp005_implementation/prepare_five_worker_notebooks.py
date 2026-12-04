"""Generate the five continuation notebooks; do not run task preparation locally."""

from pathlib import Path

import jupytext
from build_experiment import build_dependencies

experiment = Path(__file__).resolve().parents[2] / "experiments/exp005_external_rebench_edit_sft"
for index in range(5):
    kind = f"deps_worker_{index + 1:03d}"
    build_dependencies(kind)
    source = experiment / f"{experiment.name}_{kind}.py"
    notebook = jupytext.read(source)
    jupytext.write(notebook, source.with_suffix(".ipynb"))
    restored = jupytext.reads(jupytext.writes(notebook, fmt="py:percent"), fmt="py:percent")
    assert [(cell.cell_type, cell.source) for cell in notebook.cells] == [
        (cell.cell_type, cell.source) for cell in restored.cells
    ]
print("Generated five notebooks and verified cell round trips; no Kaggle job was pushed.")
