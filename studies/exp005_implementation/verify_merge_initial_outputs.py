import json
from pathlib import Path
from inspect_output_inventory import inspect

rows = [inspect({'kind': f'deps_merge_{i:03d}', 'kernel': f'kentookumura/exp005-external-rebench-edit-sft-deps-merge-{i:03d}', 'version': 1}) for i in (1, 2)]
path = Path('experiments/exp005_external_rebench_edit_sft/artifacts/consolidation_cell_repair/initial_outputs.json')
path.write_text(json.dumps(rows, indent=2) + '\n')
print(json.dumps(rows, indent=2))
