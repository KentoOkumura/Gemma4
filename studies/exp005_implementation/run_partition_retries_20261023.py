"""One approved retry per worker after its matching setup failure; never cancel."""
import argparse
import copy
import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path
from datetime import datetime

from kaggle.api.kaggle_api_extended import KaggleApi
import run_corpus_parallel_20261023 as chain
import run_environment_repair as repair
from inspect_output_inventory import inspect
from api_deadline import read_with_deadline

STATE = chain.ART / 'corpus_partition_retries_20261023.json'
LOG = chain.ART / 'corpus_partition_retries_20261023.log'
FIX = chain.ART / 'teacher_partition_config_repair_20261023.json'
AUTHORIZATION = '2026-10-23 user: 5本を各1回再実行する（終了・原因の確認後、推奨）; 001-003 v2, 004 v3, 005 v2; no cancellation.'
ACTIVE = {'RUNNING', 'QUEUED', 'PENDING'}


def validate_resume(state):
    if state.get('authorization') != AUTHORIZATION or state.get('phase') != 'waiting_for_source_end':
        raise ValueError('retry_resume_not_authorized_or_already_finished')
    expected = {'data_worker_001': (1, 2), 'data_worker_002': (1, 2),
                'data_worker_003': (1, 2), 'data_worker_004': (2, 3), 'data_worker_005': (1, 2)}
    if set(state['jobs']) != set(expected):
        raise ValueError('retry_resume_target_set_changed')
    for kind, job in state['jobs'].items():
        if (job['source_version'], job['target_version']) != expected[kind]:
            raise ValueError('retry_resume_version_changed')
        if job['phase'] == 'waiting_for_source_end' and job['push_attempted'] is False:
            continue
        if job['phase'] == 'started' and job['push_attempted'] is True and job['version'] == job['target_version']:
            continue
        if job['phase'] == 'blocked':
            continue
        raise ValueError('retry_resume_uncertain_dispatch')


def current_started_labels(state):
    current = json.loads(chain.STATE.read_text())['jobs']
    return [f'{kind[-3:]} v{current[kind]["version"]}'
            for kind, job in state['jobs'].items() if job['phase'] == 'started']


def save(state, **updates):
    state.update(at_jst=chain.now(), **updates)
    repair.execution.save(STATE, state)


def observe(state, kind, stage, operation):
    """Record which read is active; a failed read never authorizes a push."""
    job = state['jobs'][kind]
    started = time.monotonic()
    save(state, active_read={'kind': kind, 'stage': stage, 'kernel': job['kernel'],
                            'started_at_jst': chain.now(), 'timeout_seconds': state['read_timeout_seconds']})
    try:
        result = read_with_deadline(operation, state['read_timeout_seconds'])
    except BaseException as error:
        save(state, active_read=None, last_read={'kind': kind, 'stage': stage,
             'outcome': type(error).__name__, 'elapsed_seconds': round(time.monotonic() - started, 3)})
        raise
    save(state, active_read=None, last_read={'kind': kind, 'stage': stage,
         'outcome': 'success', 'elapsed_seconds': round(time.monotonic() - started, 3)})
    return result


def observe_source(api, state, kind):
    job = state['jobs'][kind]
    return observe(state, kind, 'source_status',
                   lambda: repair.remote_state(api, job['kernel'], job['source_version']))


def pending_source(job, remote):
    if job['push_attempted']:
        raise ValueError('retry_already_attempted')
    if remote['latest_version'] != job['source_version'] or remote['version'] != job['source_version']:
        raise ValueError('source_version_changed')
    status = remote['status']['status']
    if status in ACTIVE:
        return True
    if status != 'ERROR':
        raise ValueError('source_did_not_end_with_error')
    return False


def validate_failure(log, inventory):
    if ('ValueError: corpus_partition_config_mismatch' not in log
            or 'select_corpus_partition(CONFIG, SPLIT,' not in log):
        raise ValueError('different_or_unconfirmed_failure')
    if '"stage": "task_result"' in log or '"stage": "corpus_partition_verified"' in log:
        raise ValueError('unexpected_task_progress_preserve_output_first')
    if inventory['has_more'] or any(row['fileName'].startswith('artifacts/corpus/') for row in inventory['files']):
        raise ValueError('unexpected_corpus_output_preserve_first')


def failure_evidence(api, state, kind, job):
    from data_pipeline import file_sha
    remote = observe(state, kind, 'failed_output_inventory',
                     lambda: inspect({'kind': kind, 'kernel': job['kernel'], 'version': job['source_version']}))
    assert remote['matches_latest_version'] and remote['version_status']['status'] == 'ERROR'
    path = chain.ART / f'kaggle_{kind}_v{job["source_version"]}_retry_source_20261023.log'
    command = ['task' if shutil.which('task') else 'make', 'kaggle-logs', 'KERNEL=' + job['kernel']]
    with path.open('w') as stream:
        result = subprocess.run(['timeout', '45s', *command], cwd=repair.execution.ROOT,
                                env=repair.execution.ENV, stdout=stream, stderr=subprocess.STDOUT)
    validate_failure(path.read_text(), remote['output_inventory'])
    after = observe_source(api, state, kind)
    assert not pending_source(job, after)
    return {'log_path': str(path), 'log_sha256': file_sha(path), 'log_reader_exit_code': result.returncode,
            'remote': remote, 'after': after, 'new_processed_issues': 0}


def start_one(api, state, kind):
    from data_pipeline import file_sha
    job = state['jobs'][kind]
    assert not job['push_attempted'] and job['phase'] == 'waiting_for_source_end'
    current = json.loads(chain.STATE.read_text())
    before = copy.deepcopy(current['jobs'])
    old = before[kind]
    assert old['version'] == job['source_version']
    assert file_sha(chain.EXP / (chain.EXP.name + '_' + kind + '.py')) == job['fixed_source_sha256']
    job['source_failure'] = failure_evidence(api, state, kind, job)
    save(state)
    # Refresh metrics fingerprints, while requiring the exact approved payload.
    metadata = chain.prepare(kind)
    assert metadata == old['metadata']
    package = chain.EXP / 'kaggle' / kind / metadata['code_file']
    assert file_sha(package) == job['package_sha256']
    assert not pending_source(job, observe_source(api, state, kind))
    job.update(phase='dispatching', push_attempted=True, attempt_at_jst=chain.now())
    save(state)  # Persist before the command: an uncertain push is never repeated.
    result = repair.execution.make('push-kaggle-notebook', 'NOTEBOOK=' + kind)
    match = re.search(r'Kernel version (\d+) successfully pushed', result.stdout)
    assert match and int(match[1]) == job['target_version'], 'push_outcome_uncertain_do_not_repeat'
    job.update(phase='pushed', version=int(match[1]), pushed_at_jst=chain.now())
    save(state)
    old.update(phase='failed', failure_category='implementation_config_checked_after_runtime_path_resolution',
               failure_evidence=str(STATE), observation=job['source_failure']['after'])
    current['jobs'][kind] = {'phase': 'running', 'version': job['version'], 'kernel': job['kernel'],
                             'metadata': metadata, 'pushed_at_jst': job['pushed_at_jst'], 'history': [old],
                             'retry_evidence': str(STATE), 'additional_retry_authorized': False}
    assert all(current['jobs'][k] == v for k, v in before.items() if k != kind)
    chain.save(current, phase='authorized_partition_retries', retry_state=str(STATE), process_id=os.getpid())
    repair.execution.event('notebook_started', kind=kind, kernel=job['kernel'], version=job['version'], metadata=metadata)
    observe(state, kind, 'pushed_metadata',
            lambda: repair.execution.verify_remote_metadata(kind, metadata, job['version']))
    remote = observe(state, kind, 'pushed_status',
                     lambda: repair.remote_state(api, job['kernel'], job['version']))
    assert remote['latest_version'] == job['version']
    job.update(phase='started', observation=remote, metadata_verified=True, other_jobs_preserved=True)
    save(state)
    current['jobs'][kind].update(observation=remote, metadata_verified=True)
    chain.save(current)
    repair.execution.record({f'execution.jobs.{kind}.{job["version"]}.retry_of_version': job['source_version'],
                             f'execution.jobs.{kind}.{job["version"]}.retry_evidence': str(STATE),
                             'execution.corpus_parallel.retry_state': str(STATE)}, status='running')
    started = current_started_labels(state)
    chain.documents('設定照合修正版を開始: ' + '、'.join(started) + '。残る対象は旧versionの終了と同じ失敗原因の確認後だけ各1回再実行。実行中のcancelなし。定期監視PAUSED',
                    '[承認済み再実行の記録](artifacts/corpus_partition_retries_20261023.json)で対象versionと終了・原因確認を照合する。追加retryは行わない')
    print(json.dumps({'stage': 'authorized_retry_started', 'kind': kind, 'version': job['version'], 'at_jst': chain.now()}), flush=True)


def execute(resume=False):
    from corpus_parallel import parallel_config_digest
    from data_pipeline import file_sha
    with repair.execution.execution_lock(chain.LOCK), repair.execution.execution_lock(chain.ART / 'execution.lock'):
        assert STATE.exists() if resume else not STATE.exists(), 'Retry execution state does not match requested mode'
        config = repair.execution.config()
        fix = json.loads(FIX.read_text())
        assert fix['tests_passed'] == 329 and fix['condition_and_plan_sha_unchanged']
        checks = (chain.ART / 'partition_retry_guards_tests_20261023.log').read_text()
        assert '344 passed' in checks and 'FAILED' not in checks
        checks = (chain.ART / 'partition_retry_guards_check_20261023.log').read_text()
        assert 'All checks passed' in checks and 'already formatted' in checks
        entry = config['external_data']['corpus_parallel']
        assert parallel_config_digest(config) == entry['consumer_config_sha256']
        proof_dir = chain.ART / 'corpus_parallel_saved_v1_20261023/artifacts/corpus_saved'
        assert file_sha(proof_dir / 'verification.json') == entry['verification_sha256']
        assert file_sha(proof_dir / 'partitions.json') == entry['partitions_sha256']
        state = {'authorization': AUTHORIZATION, 'process_id': os.getpid(), 'phase': 'waiting_for_source_end',
                 'started_at_jst': chain.now(), 'lock': str(chain.LOCK), 'recurring_automation': 'PAUSED',
                 'fix_evidence': str(FIX), 'tests_passed': 344, 'jobs': {k: {**v, 'authorized': True, 'push_attempted': False,
                 'phase': 'waiting_for_source_end'} for k, v in fix['retry_candidates'].items()}}
        if resume:
            state = json.loads(STATE.read_text())
            validate_resume(state)
            state.setdefault('controller_history', []).append({'process_id': state['process_id'], 'resumed_at_jst': chain.now()})
            state['process_id'] = os.getpid()
            chain.save(json.loads(chain.STATE.read_text()), process_id=os.getpid())
        state['read_timeout_seconds'] = config['runtime']['kaggle_log_status_interval_seconds']
        save(state, active_read=None)
        repair.execution.record({'execution.runner': {'process_id': os.getpid(), 'state': 'conditional_partition_retries',
            'entrypoint': str(Path(__file__).resolve()), 'lock': str(chain.LOCK), 'heartbeat': str(STATE)},
            'execution.corpus_parallel.retry_state': str(STATE), 'execution.corpus_parallel.retry_authorization': AUTHORIZATION}, status='running')
        api = KaggleApi(); api.authenticate()
        elapsed = (datetime.fromisoformat(chain.now()) - datetime.fromisoformat(state['started_at_jst'])).total_seconds()
        deadline = time.monotonic() + max(0, config['runtime']['notebook_time_limit_hours'] * 3600 - elapsed)
        order = ['data_worker_005', 'data_worker_001', 'data_worker_002', 'data_worker_003', 'data_worker_004']
        while time.monotonic() < deadline:
            pending = [kind for kind in order if state['jobs'][kind]['phase'] == 'waiting_for_source_end']
            if not pending:
                break
            for kind in pending:
                job = state['jobs'][kind]
                try:
                    remote = observe_source(api, state, kind)
                except Exception as error:
                    job['observation_error'] = type(error).__name__
                    job['consecutive_api_errors'] = job.get('consecutive_api_errors', 0) + 1
                    if job['consecutive_api_errors'] >= 5:
                        job.update(phase='blocked', reason='repeated_status_api_failure_no_push')
                    save(state)
                    continue
                job.update(last_source_observation=remote, consecutive_api_errors=0)
                save(state)
                try:
                    if not pending_source(job, remote):
                        start_one(api, state, kind)
                except Exception as error:
                    job.update(phase='blocked', reason=str(error)[:1200], error_type=type(error).__name__)
                    save(state)
                    print(json.dumps({'stage': 'retry_blocked', 'kind': kind, 'reason': job['reason']}), flush=True)
            if any(j['phase'] == 'waiting_for_source_end' for j in state['jobs'].values()):
                time.sleep(config['runtime']['kaggle_log_retry_seconds'])
        for job in state['jobs'].values():
            if job['phase'] == 'waiting_for_source_end':
                job.update(phase='blocked', reason='observation_window_ended_no_push')
        complete = all(j['phase'] == 'started' for j in state['jobs'].values())
        save(state, phase='all_five_started' if complete else 'finished_with_blocked_targets', finished_at_jst=chain.now())
        repair.execution.record({'execution.runner.state': 'finished', 'execution.corpus_parallel.retry_phase': state['phase']})
        if complete:
            chain.documents('承認済みの再実行を開始済み。最新version: ' + '、'.join(current_started_labels(state)) + '。元の各再実行で終了・原因・公開教師出力なしを個別確認。単発継続処理は終了、定期監視PAUSED',
                            '[再実行の証拠](artifacts/corpus_partition_retries_20261023.json)を参照し、新versionの割当検証・課題件数・保存出力を確認する')
        else:
            chain.documents('承認済みの再実行処理が終了し、一部対象は原因未確認または操作結果未確定のため保留。',
                            '[再実行の証拠](artifacts/corpus_partition_retries_20261023.json)の対象別reasonを確認する。自動再push・cancelは行わない')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--detach', action='store_true')
    parser.add_argument('--resume', action='store_true', help='Keep completed attempts and resume only still-pending authorizations')
    args = parser.parse_args()
    if args.detach:
        if args.resume:
            validate_resume(json.loads(STATE.read_text()))
        else:
            assert not STATE.exists(), 'Existing retry execution must not be duplicated'
        with LOG.open('a') as stream:
            child = subprocess.Popen(['uv', 'run', 'python', str(Path(__file__).resolve()), *(['--resume'] if args.resume else [])], cwd=repair.execution.ROOT,
                env=repair.execution.ENV, stdin=subprocess.DEVNULL, stdout=stream, stderr=subprocess.STDOUT, start_new_session=True)
        print(json.dumps({'launcher_pid': child.pid, 'state': str(STATE), 'log': str(LOG)}))
    else:
        execute(resume=args.resume)
