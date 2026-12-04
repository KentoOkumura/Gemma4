import collections
import hashlib
import json
from pathlib import Path
import yaml
exp = Path('experiments/exp005_external_rebench_edit_sft')
c = yaml.safe_load((exp / 'config.yaml').read_text())
records = {}
for p in (exp / 'artifacts/kaggle_metadata').glob('*-preserved.json'):
    r = json.loads(p.read_text())
    m = p.with_name(p.name.replace('-preserved', '-manifest'))
    records[r['kernel']] = (r, m)
receipts = collections.defaultdict(list)
rows = []
for root in c['external_data']['dependency_dirs']:
    k = root.removeprefix('/kaggle/input/notebooks/').removesuffix('/artifacts/checkpoint')
    r, p = records[k]
    m = json.loads(p.read_text())
    assert hashlib.sha256(p.read_bytes()).hexdigest() == r['manifest_sha256'] == c['external_data']['dependency_part_manifests'][root]
    for name, sha in m['files'].items():
        if name.startswith('dependency_receipts/'):
            receipts[name].append(sha)
    rows.append({'kernel':k, 'bytes':m.get('output_bytes'), 'files':len(m['files']), 'receipts':sum(n.startswith('dependency_receipts/') for n in m['files'])})
print(json.dumps({'parts':len(rows), 'bytes':sum(r['bytes'] or 0 for r in rows), 'max_bytes':max(r['bytes'] or 0 for r in rows), 'missing_sizes':[r for r in rows if r['bytes'] is None], 'receipt_files':sum(len(s) for s in receipts.values()), 'unique_receipts':len(receipts), 'conflicting_receipts':{n:s for n,s in receipts.items() if len(set(s))>1}, 'duplicate_identical_receipts':sum(len(s)>1 for s in receipts.values()), 'largest':sorted(rows,key=lambda r:r['bytes'] or 0)[-5:]}, indent=2))
