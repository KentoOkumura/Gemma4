"""Bounded exact-version status/log evidence for the one authorized parallel chain."""
import argparse
import hashlib
import json
import os
import signal
import subprocess
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from kaggle.api.kaggle_api_extended import KaggleApi
import run_environment_repair as repair

ART = repair.execution.ARTIFACTS
STATE = ART / 'corpus_parallel_run_20261023.json'
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--logs', action='store_true')
parser.add_argument('--inventory', action='store_true')
args = parser.parse_args()
state = json.loads(STATE.read_text())
api = KaggleApi(); api.authenticate()
pid = state['process_id']
proc = Path('/proc') / str(pid)
process = {'pid': pid, 'exists': proc.exists()}
if proc.exists():
    process['cmdline'] = (proc / 'cmdline').read_bytes().decode().replace('\0', ' ').strip()
locks = subprocess.run(['lslocks', '-o', 'PID,TYPE,MODE,PATH', '--noheadings'], capture_output=True, text=True, check=True).stdout
process['os_locks'] = [line.strip() for line in locks.splitlines() if 'corpus_parallel_run_20261023.lock' in line or '/execution.lock' in line]
process['children'] = (proc / 'task' / str(pid) / 'children').read_text().strip() if proc.exists() else ''
observations = {}
for kind, job in state['jobs'].items():
    if 'version' not in job:
        observations[kind] = {'phase': job['phase'], 'version': None}
        continue
    remote = repair.remote_state(api, job['kernel'], job['version'])
    assert remote['latest_version'] == job['version']
    item = {'phase': job['phase'], 'version': job['version'], 'kernel': job['kernel'], 'remote': remote}
    if args.inventory:
        from inspect_output_inventory import inspect
        item['inventory'] = inspect({'kind': kind, 'kernel': job['kernel'], 'version': job['version']})
    if args.logs:
        events, stop, size = [], 'stream_end', 0
        def timed_out(*_):
            raise TimeoutError()
        signal.signal(signal.SIGALRM, timed_out)
        signal.alarm(10)
        try:
            for event in api.kernels_logs_stream(job['kernel']):
                data = str(event.get('data', ''))
                size += len(data.encode())
                if size > 2_000_000:
                    raise ValueError('bounded_log_limit')
                events.append(event)
        except Exception as error:
            stop = type(error).__name__
        finally:
            signal.alarm(0)
        after = repair.remote_state(api, job['kernel'], job['version'])
        assert after['latest_version'] == job['version']
        log = ''.join(str(event.get('data', '')) for event in events)
        path = ART / f'kaggle_{kind}_v{job["version"]}_parallel_20261023.log'
        path.write_text(log)
        markers, outcomes = [], []
        for line in log.splitlines():
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict):
                if row.get('stage') == 'task_result':
                    outcomes.append(row)
                elif row.get('stage'):
                    markers.append(row)
        item['log'] = {'path': str(path), 'bytes': len(log.encode()), 'sha256': hashlib.sha256(log.encode()).hexdigest(),
                       'events': len(events), 'stop': stop, 'tail': log.splitlines()[-12:],
                       'last_markers': markers[-5:], 'new_task_results': len(outcomes),
                       'teacher_examples': sum(row.get('teacher_examples', 0) for row in outcomes)}
    observations[kind] = item
report = {'at_jst': datetime.now(ZoneInfo('Asia/Tokyo')).isoformat(), 'phase': state['phase'],
          'process': process, 'jobs': observations, 'error': state.get('error'),
          'proof': state['jobs'].get('corpus_saved_v5', {}).get('proof')}
repair.execution.save(ART / 'corpus_parallel_observation_20261023.json', report)
print(json.dumps(report, ensure_ascii=False, indent=2))
