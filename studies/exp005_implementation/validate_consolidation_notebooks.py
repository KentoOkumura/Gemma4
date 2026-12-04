import ast
import json
from pathlib import Path

import jupytext

exp = Path('experiments/exp005_external_rebench_edit_sft')
plan = json.loads((exp / 'artifacts/dependency_consolidation_plan.json').read_text())
for group in plan['groups']:
    path = exp / f"{exp.name}_{group['kind']}.ipynb"
    notebook = jupytext.read(path)
    for cell in notebook.cells:
        if cell.cell_type == 'code':
            ast.parse(cell.source)
    assert jupytext.writes(notebook, fmt='py:percent') == jupytext.writes(jupytext.read(path.with_suffix('.py')), fmt='py:percent')
print(f"All {len(plan['groups'])} paired notebooks parse and round-trip")
