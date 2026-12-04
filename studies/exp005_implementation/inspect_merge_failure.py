import ast
import json
from pathlib import Path

import nbformat
from kaggle.api.kaggle_api_extended import KaggleApi

exp = Path('experiments/exp005_external_rebench_edit_sft')
source = exp / f'{exp.name}_deps_merge_001.py'
nb = nbformat.read(source.with_suffix('.ipynb'), as_version=4)
print(json.dumps([{'type': c.cell_type, 'lines': len(c.source.splitlines()), 'start': c.source[:200], 'end': c.source[-150:]} for c in nb.cells], indent=2))
py_ast = ast.parse(source.read_text())
nb_ast = ast.parse('\n\n'.join(c.source for c in nb.cells if c.cell_type == 'code'))
print('ast_equal', ast.dump(py_ast, include_attributes=False) == ast.dump(nb_ast, include_attributes=False))
api = KaggleApi()
api.authenticate()
for i in (1,2,3):
    kernel = f'kentookumura/exp005-external-rebench-edit-sft-deps-merge-{i:03d}'
    try:
        print(kernel, str(api.kernels_status(kernel).status))
    except Exception as error:
        print(kernel, type(error).__name__, str(error)[:200])
