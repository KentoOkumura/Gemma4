from pathlib import Path
import hashlib
import json
import yaml
from kaggle.api.kaggle_api_extended import KaggleApi

exp = Path.cwd() / 'experiments/exp004_budget_control_local_edit'
config = yaml.safe_load((exp / 'config.yaml').read_text())
api = KaggleApi()
api.authenticate()
output = exp / 'artifacts/input_preflight'
output.mkdir(parents=True, exist_ok=True)
items = [
    ('metric/gemma-4-developer-agent-wheelhouse/29', name, sha)
    for name, sha in config['runtime']['official_wheels'].items()
] + [
    ('kentookumura/gemma4-exp001-evaluation-wheels/5', 'wheel_manifest.json', config['runtime']['evaluation_environment']['wheel_manifest_sha256']),
    ('kentookumura/gemma4-exp001-environment-audit/1', 'audit_cache.json', config['runtime']['evaluation_environment']['audit_sha256']),
]
proof = []
for source, name, expected in items:
    target = output / source.replace('/', '_')
    target.mkdir(parents=True, exist_ok=True)
    api.dataset_download_file(source, name, path=str(target), quiet=True)
    raw = (target / name).read_bytes()
    observed = hashlib.sha256(raw).hexdigest()
    record = {'source': source, 'file': name, 'expected_sha256': expected, 'observed_sha256': observed, 'matches': expected == observed}
    print(json.dumps(record), flush=True)
    proof.append(record)
    if expected != observed:
        raise ValueError('Pinned execution input changed: ' + name)
(output / 'checked_inputs.json').write_text(json.dumps(proof, indent=2) + '\n')
