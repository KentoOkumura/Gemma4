"""Read current worker003 version status and bounded output listing without dispatch."""
import json
import hashlib
from concurrent.futures import ThreadPoolExecutor

import run_corpus_parallel_20261023 as chain
from inspect_output_inventory import inspect

state = json.loads(chain.STATE.read_text())
jobs = [{'kind': kind, 'kernel': job['kernel'], 'version': job['version']}
        for kind, job in state['jobs'].items() if kind.startswith('data_worker_')]
with ThreadPoolExecutor(max_workers=3) as pool:
    observations = list(pool.map(inspect, jobs))
report = {'at_jst': chain.now(), 'observations': observations, 'no_push_or_cancel': True}
path = chain.ART / 'worker003_failure_observation_20261023.json'
chain.repair.execution.save(path, report)
print(json.dumps(report, ensure_ascii=False, indent=2))

# Keep the old failed execution and the latest execution separate.
retry_state = json.loads((chain.ART / 'corpus_partition_retries_20261023.json').read_text())
retry = retry_state['jobs']['data_worker_003']
worker = state['jobs']['data_worker_003']
assert worker['version'] == 2 and retry['version'] == 2
log_path = chain.ART / 'kaggle_data_worker_003_failure_current_20261023.log'
log_text = log_path.read_text()
with ThreadPoolExecutor(max_workers=2) as pool:
    versions = list(pool.map(inspect, [
        {'kind': 'data_worker_003', 'kernel': worker['kernel'], 'version': version}
        for version in (1, 2)
    ]))
events = []
for line in log_text.splitlines():
    if line.startswith('{'):
        try:
            events.append(json.loads(line))
        except ValueError:
            pass
report.update(
    version_recheck_at_jst=chain.now(),
    version_recheck=versions,
    prior_retry={'pushed_at_jst': retry['pushed_at_jst'], 'version': 2,
                 'source_failure': retry['source_failure'],
                 'authorization': retry_state['authorization']},
    current_log={'path': str(log_path), 'sha256': hashlib.sha256(log_path.read_bytes()).hexdigest(),
                 'version': 2, 'reader_exit_code': 124,
                 'code_started': 'Prepared 3 Kaggle support files' in log_text,
                 'official_wheels_verified': [e for e in events if e.get('stage') == 'official_wheels_verified'],
                 'dependency_install_completed': 'Successfully installed adk-eval-core' in log_text,
                 'traceback_seen': 'Traceback (most recent call last)' in log_text,
                 'new_task_result_events': sum(e.get('stage') == 'task_result' for e in events),
                 'new_processed_issues': None,
                 'progress_limit': 'Initialization evidence only; task processing not yet verified.'},
)
chain.repair.execution.save(path, report)
print(json.dumps({'evidence': str(path), 'at_jst': report['version_recheck_at_jst'],
                  'versions': versions, 'log': report['current_log']}, ensure_ascii=False, indent=2))
