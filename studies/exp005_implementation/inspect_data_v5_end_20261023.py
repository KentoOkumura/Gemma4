"""Read exact data v5 status, logs, and small corpus metadata; never dispatch."""
import hashlib
import json
import signal
from collections import Counter
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from kaggle.api.kaggle_api_extended import KaggleApi
from inspect_output_inventory import inspect
from run_environment_repair import fetch_json

ART = Path('experiments/exp005_external_rebench_edit_sft/artifacts')
DEST = ART / 'data_v5_end_metadata_20261023'
JOB = {'kind': 'data', 'kernel': 'kentookumura/exp005-external-rebench-edit-sft-data', 'version': 5}
before = inspect(JOB)
assert before['latest_version'] == 5, before
print(json.dumps({'remote': before}, ensure_ascii=False), flush=True)
api = KaggleApi()
api.authenticate()
events = []
def timeout(*_):
    raise TimeoutError()
signal.signal(signal.SIGALRM, timeout)
signal.alarm(45)
stop = 'stream_end'
try:
    size = 0
    for event in api.kernels_logs_stream(JOB['kernel']):
        size += len(str(event.get('data', '')).encode())
        if size > 8_000_000:
            raise ValueError('Log exceeds bounded evidence budget')
        events.append(event)
except Exception as error:
    stop = type(error).__name__
finally:
    signal.alarm(0)
LOG = ART / 'kaggle_data_v5_end_20261023.log'
LOG.write_text(''.join(str(e.get('data', '')) for e in events))
(ART / 'kaggle_data_v5_events_20261023.json').write_text(json.dumps(events, ensure_ascii=False))
fetched = {}
for name in ('input_manifest.json', 'diagnostics.json', 'split_manifest.json'):
    try:
        value, digest = fetch_json(api, JOB['kernel'], 5, 'artifacts/corpus/' + name, DEST)
        fetched[name] = {'sha256': digest, 'value': value}
    except Exception as error:
        response = getattr(error, 'response', None)
        fetched[name] = {'error': type(error).__name__, 'http_status': response.status_code if response is not None else None}
after = inspect(JOB)
assert after['latest_version'] == 5
rows, markers = [], []
for event in events:
    for line in str(event.get('data', '')).splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if not isinstance(row, dict):
            continue
        if row.get('stage') == 'task_result':
            rows.append(row)
        elif row.get('stage') or 'split_counts' in row:
            markers.append({'time': event.get('time'), **row})
assert len({r['instance_id'] for r in rows}) == len(rows)
manifest = fetched.get('input_manifest.json', {}).get('value', {})
for name in ('diagnostics.json', 'split_manifest.json'):
    if name in manifest.get('files', {}) and 'sha256' in fetched[name]:
        assert manifest['files'][name] == fetched[name]['sha256']
report = {
    'at_jst': datetime.now(ZoneInfo('Asia/Tokyo')).isoformat(),
    'remote_before': before, 'remote_after': after,
    'log': {'path': str(LOG), 'bytes': LOG.stat().st_size, 'sha256': hashlib.sha256(LOG.read_bytes()).hexdigest(), 'events': len(events), 'stop': stop},
    'metadata': fetched, 'markers': markers,
    'task_result_count': len(rows),
    'new_task_teacher_examples': sum(r['teacher_examples'] for r in rows),
    'task_outcomes': dict(Counter('environment_verified' if r['environment_verified'] else (r.get('reason') or 'unknown').split(':', 1)[0] for r in rows)),
    'sphinx': [r for r in rows if r['instance_id'] == 'tox-dev__sphinx-autodoc-typehints-474'],
    'last_task_results': rows[-3:], 'last_log_lines': LOG.read_text().splitlines()[-22:],
    'all_output_files_verified_locally': False, 'additional_push_performed': False,
}
target = ART / 'data_v5_end_observation_20261023.json'
target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
small = {k: v for k, v in report.items() if k not in ('metadata', 'remote_before', 'remote_after')}
small['metadata'] = {name: {**{k: v for k,v in item.items() if k != 'value'}, 'summary': {k:v for k,v in item.get('value', {}).items() if k not in ('files', 'splits', 'groups', 'task_order', 'tasks', 'repo_clusters')}} for name, item in fetched.items()}
print(json.dumps(small, ensure_ascii=False, indent=2), flush=True)
