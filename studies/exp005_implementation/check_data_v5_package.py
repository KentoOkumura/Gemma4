"""Check the current data package without sending it."""
import json
from pathlib import Path

root = Path('experiments/exp005_external_rebench_edit_sft')
path = root/'kaggle/data'/f'{root.name}_data.ipynb'
notebook = json.loads(path.read_text())
for cell in notebook['cells']:
    if cell['cell_type'] == 'code': cell['outputs'] = []
    if isinstance(cell.get('source'),list): cell['source'] = ''.join(cell['source'])
report = {'serialized_bytes':len(json.dumps(notebook).encode()),'file_bytes':path.stat().st_size}
(root/'artifacts/data_v5_package_size_20261022.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report))
