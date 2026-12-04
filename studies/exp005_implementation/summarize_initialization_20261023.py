"""Summarize bounded teacher-worker initialization observations."""
import hashlib
import json
from pathlib import Path

ART = Path('experiments/exp005_external_rebench_edit_sft/artifacts')
report = json.loads((ART / 'corpus_parallel_observation_20261023.json').read_text())
print(json.dumps({k: report.get(k) for k in ('at_jst', 'phase', 'process')}, indent=2))
for kind, item in report['jobs'].items():
    if not kind.startswith('data_worker_'):
        continue
    path = ART / f'kaggle_{kind}_v{item["version"]}_initialization_20261023.log'
    log = path.read_text() if path.exists() else ''
    lines = log.splitlines()
    print(json.dumps({'kind': kind, 'version': item['version'], 'remote': item['remote'],
                      'inventory': item.get('inventory'), 'log_bytes': len(log.encode()),
                      'log_sha256': hashlib.sha256(log.encode()).hexdigest(),
                      'task_result_lines': sum('"stage": "task_result"' in line for line in lines),
                      'tail': lines[-7:]}, indent=2))
old = ART / 'kaggle_data_v5_events_20261023.json'
if old.exists():
    events = json.loads(old.read_text())
    print('prior_event_schema', type(events).__name__, list(events)[:3] if isinstance(events, dict) else len(events))
    if isinstance(events, list):
        for event in events:
            data = str(event.get('data', ''))
            if any(s in data for s in ('official_wheels_verified', 'Successfully installed', 'split_counts', 'repair_inputs', 'corpus_partition')):
                print(json.dumps(event)[:2500])
