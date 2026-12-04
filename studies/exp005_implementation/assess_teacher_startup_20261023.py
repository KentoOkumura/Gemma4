"""Collect bounded logs and exact-version status without changing remote jobs."""

import hashlib
import json
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import run_corpus_parallel_20261023 as chain
from inspect_output_inventory import inspect


def collect(job):
    before = inspect(job)
    path = chain.ART / f'kaggle_{job["kind"]}_v{job["version"]}_startup_1535_20261023.log'
    with path.open('w') as output:
        result = subprocess.run(
            ['timeout', '45s', 'make', 'kaggle-logs', 'KERNEL=' + job['kernel']],
            cwd=chain.EXP.parents[1], stdout=output, stderr=subprocess.STDOUT,
            env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1', UV_CACHE_DIR='/tmp/uv-cache'),
            check=False,
        )
    after = inspect(job)
    raw = path.read_bytes()
    log = raw.decode(errors='replace')
    events = []
    for line in log.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict) and event not in events:
            events.append(event)
    prior = []
    for pattern in (f'kaggle_{job["kind"]}_v{job["version"]}_initialization_20261023.log',
                    f'kaggle_{job["kind"]}_v{job["version"]}_start_20261023.log'):
        previous = chain.ART / pattern
        if previous.exists():
            previous_text = previous.read_text(errors='replace')
            previous_events = []
            for line in previous_text.splitlines():
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                if isinstance(event, dict) and event not in previous_events:
                    previous_events.append(event)
            prior.append({'path': str(previous), 'previous_events': previous_events,
                          'new_events': [e for e in events if e not in previous_events]})
    return {
        **job, 'observed_at_jst': chain.now(), 'before': before, 'after': after,
        'log_version_verified': before.get('latest_version') == after.get('latest_version') == job['version'],
        'log_path': str(path), 'log_sha256': hashlib.sha256(raw).hexdigest(),
        'log_reader_exit_code': result.returncode, 'log_bytes': len(raw),
        'events': events, 'package_install_complete': 'Successfully installed adk-eval-core' in log,
        'error_lines': [line for line in log.splitlines() if any(
            word in line for word in ('Traceback (most recent call last)', 'Error:', 'FAILED', 'failureMessage'))][-15:],
        'last_lines': log.splitlines()[-6:], 'prior_log_comparison': prior,
        'task_results_observed': sum(e.get('stage') == 'task_result' for e in events),
        'elapsed_since_push_minutes': (datetime.fromisoformat(chain.now()) - datetime.fromisoformat(job['pushed_at_jst'])).total_seconds() / 60,
    }


def main():
    state = json.loads(chain.STATE.read_text())
    jobs = [{**{key: item[key] for key in ('kernel', 'version', 'pushed_at_jst')}, 'kind': kind}
            for kind, item in state['jobs'].items() if kind.startswith('data_worker_')]
    with ThreadPoolExecutor(max_workers=5) as pool:
        rows = list(pool.map(collect, jobs))
    metrics = json.loads((chain.EXP / 'metrics.json').read_text())
    runner = metrics['evidence']['execution']['runner']
    proc = Path('/proc') / str(runner['process_id'])
    process = {'runner': runner, 'exists': proc.exists()}
    if proc.exists():
        process.update(cmdline=(proc / 'cmdline').read_bytes().decode().replace('\0', ' '),
                       wchan=(proc / 'wchan').read_text(),
                       children=(proc / 'task' / proc.name / 'children').read_text(),
                       status_lines=[line for line in (proc / 'status').read_text().splitlines()
                                     if line.startswith(('State:', 'Threads:', 'VmRSS:'))])
    locks = subprocess.run(['lslocks', '-o', 'PID,TYPE,MODE,PATH', '--noheadings'],
                           capture_output=True, text=True, check=True).stdout
    process['locks'] = [line.strip() for line in locks.splitlines()
                        if str(chain.LOCK) in line or str(chain.ART / 'execution.lock') in line]
    report = {'at_jst': chain.now(), 'jobs': rows, 'process': process,
              'no_push_or_cancel': True, 'task_progress_from_new_version_events_only': True}
    path = chain.ART / 'teacher_startup_assessment_20261023T1535.json'
    chain.repair.execution.save(path, report)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
