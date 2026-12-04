"""Run the explicitly approved worker005 v3 once, preserving the other retry authorizations."""
import argparse
import copy
import json
import os
import re
import signal
import subprocess
import time
from pathlib import Path

from kaggle.api.kaggle_api_extended import KaggleApi
from inspect_output_inventory import inspect
import run_corpus_parallel_20261023 as chain
import run_environment_repair as repair
import run_partition_retries_20261023 as retries

KIND = 'data_worker_005'
RECEIPT = chain.ART / 'worker005_v3_retry_20261023.json'
FAILURE = chain.ART / 'worker005_v2_mount_failure_20261023.json'
AUTHORIZATION = '2026-10-23 user: 005だけv3で1回再実行する（推奨）'


def assert_failed_source(api, kernel):
    remote = repair.remote_state(api, kernel, 2)
    assert remote['latest_version'] == remote['version'] == 2, 'Version changed; do not push'
    assert remote['status']['status'] == 'ERROR'
    reason = remote['status'].get('failureMessage', '')
    assert 'ERRORED_MOUNTING_DATASET' in reason and 'gemma-4-31b-it-qat-q4_0-unquantized/2' in reason
    return remote


def handoff_controller(receipt, receipt_path=RECEIPT):
    state = json.loads(retries.STATE.read_text())
    retries.validate_resume(state)
    pid = state['process_id']
    proc = Path('/proc') / str(pid)
    assert str(retries.__file__) in (proc / 'cmdline').read_bytes().decode().replace('\0', ' ')
    # Replace only this local polling process at its sleep boundary, never a Kaggle job.
    for _ in range(180):
        if (proc / 'wchan').read_text().strip() == 'hrtimer_nanosleep' and not (proc / 'task' / str(pid) / 'children').read_text().strip():
            os.kill(pid, signal.SIGSTOP)
            for _ in range(100):
                if re.search(r'^State:\s+T', (proc / 'status').read_text(), re.M):
                    break
                time.sleep(0.01)
            else:
                os.kill(pid, signal.SIGCONT)
                raise RuntimeError('Unable to quiesce controller')
            try:
                assert not (proc / 'task' / str(pid) / 'children').read_text().strip()
                stopped_state = json.loads(retries.STATE.read_text())
                retries.validate_resume(stopped_state)
                assert stopped_state['process_id'] == pid
                receipt.update(previous_controller_pid=pid, controller_handoff='quiesced_before_local_restart',
                               other_retry_authorizations=copy.deepcopy(stopped_state['jobs']))
                repair.execution.save(receipt_path, receipt)
                os.kill(pid, signal.SIGTERM)
                os.kill(pid, signal.SIGCONT)
                for _ in range(100):
                    if not proc.exists() or re.search(r'^State:\s+Z', (proc / 'status').read_text(), re.M):
                        return
                    time.sleep(0.05)
                raise RuntimeError('Controller did not exit; no retry sent')
            except BaseException:
                if proc.exists():
                    os.kill(pid, signal.SIGCONT)
                raise
        time.sleep(0.25)
    raise RuntimeError('Controller busy; no retry sent')


def execute():
    from data_pipeline import file_sha
    assert not RECEIPT.exists(), 'This authorization already has a receipt; inspect, never resend'
    checks = (chain.ART / 'worker005_v3_handoff_tests_20261023.log').read_text()
    assert '353 passed' in checks and 'FAILED' not in checks
    checks = (chain.ART / 'worker005_v3_handoff_check_20261023.log').read_text()
    assert 'All checks passed' in checks and 'already formatted' in checks
    failure = json.loads(FAILURE.read_text())
    candidate = failure['retry_candidate']
    assert candidate['version'] == 3 and candidate['validation_complete'] and candidate['same_package_as_v2']
    source = chain.EXP / (chain.EXP.name + '_' + KIND + '.py')
    assert file_sha(source) == candidate['source_sha256']
    api = KaggleApi(); api.authenticate()
    remote = assert_failed_source(api, failure['kernel'])
    inventory = inspect({'kind': KIND, 'kernel': failure['kernel'], 'version': 2})
    assert inventory['matches_latest_version'] and inventory['version_status']['status'] == 'ERROR'
    assert not inventory['output_inventory']['files'] and not inventory['output_inventory']['has_more']
    receipt = {'authorization': AUTHORIZATION, 'at_jst': chain.now(), 'phase': 'prepared', 'kind': KIND,
               'kernel': failure['kernel'], 'source_version': 2, 'authorized_target_version': 3,
               'source_remote': remote, 'source_inventory': inventory, 'candidate': candidate,
               'push_attempted': False, 'recurring_automation': 'PAUSED'}
    handoff_controller(receipt)
    try:
        with repair.execution.execution_lock(chain.LOCK), repair.execution.execution_lock(chain.ART / 'execution.lock'):
            state = json.loads(chain.STATE.read_text())
            previous = copy.deepcopy(state['jobs'])
            old = previous[KIND]
            assert old['version'] == 2
            metadata = chain.prepare(KIND)
            assert metadata == old['metadata']
            package = chain.EXP / 'kaggle' / KIND / metadata['code_file']
            assert file_sha(package) == candidate['package_sha256']
            assert file_sha(source) == candidate['source_sha256']
            assert_failed_source(api, old['kernel'])
            receipt.update(phase='dispatching', push_attempted=True, attempt_at_jst=chain.now(), metadata=metadata)
            repair.execution.save(RECEIPT, receipt)
            result = repair.execution.make('push-kaggle-notebook', 'NOTEBOOK=' + KIND)
            match = re.search(r'Kernel version (\d+) successfully pushed', result.stdout)
            assert match and int(match[1]) == 3, 'Push outcome uncertain; never repeat automatically'
            receipt.update(phase='pushed', version=3, pushed_at_jst=chain.now())
            repair.execution.save(RECEIPT, receipt)
            old.update(phase='failed', failure_category=failure['failure_category'], failure_evidence=str(FAILURE), observation=remote)
            state['jobs'][KIND] = {'phase': 'running', 'version': 3, 'kernel': old['kernel'], 'metadata': metadata,
                                  'pushed_at_jst': receipt['pushed_at_jst'], 'history': [old],
                                  'retry_evidence': str(RECEIPT), 'additional_retry_authorized': False}
            assert all(state['jobs'][key] == row for key, row in previous.items() if key != KIND)
            chain.save(state)
            repair.execution.event('notebook_started', kind=KIND, kernel=old['kernel'], version=3, metadata=metadata)
            repair.execution.verify_remote_metadata(KIND, metadata, 3)
            observation = repair.remote_state(api, old['kernel'], 3)
            assert observation['latest_version'] == observation['version'] == 3
            receipt.update(phase='started', observation=observation, metadata_verified=True,
                           other_worker_state_preserved=True, finished_at_jst=chain.now())
            repair.execution.save(RECEIPT, receipt)
            state['jobs'][KIND].update(observation=observation, metadata_verified=True)
            chain.save(state)
            repair.execution.record({'execution.jobs.data_worker_005.3.retry_of_version': 2,
                'execution.jobs.data_worker_005.3.retry_evidence': str(RECEIPT),
                'execution.corpus_parallel.worker005_additional_retry_authorized': False,
                'execution.corpus_parallel.worker005_v3_retry': str(RECEIPT)}, status='running')
            chain.documents('005 v2のモデル入力接続失敗を受け、明示承認に従い同一条件v3を1回開始。'
                            '他4本の終了・原因確認後の各1回再実行は実行記録を引き継いで継続。定期監視PAUSED',
                            '[005 v3の再実行証拠](artifacts/worker005_v3_retry_20261023.json)を参照し、'
                            'v3の入力接続・起動ログ・新規課題件数を確認する。追加retryは行わない')
    except Exception as error:
        receipt.update(error_type=type(error).__name__, error=str(error)[:1200], attention_required=True)
        repair.execution.save(RECEIPT, receipt)
        raise
    finally:
        # The old per-worker authorization state is preserved byte-for-byte in jobs.
        current = json.loads(retries.STATE.read_text())
        assert current['jobs'] == receipt['other_retry_authorizations']
        result = repair.execution.command(['uv', 'run', 'python', str(Path(retries.__file__).resolve()), '--detach', '--resume'])
        receipt['controller_resume_requested_at_jst'] = chain.now()
        receipt['controller_resume_result'] = result.stdout.strip()
        repair.execution.save(RECEIPT, receipt)
    print(json.dumps({'kind': KIND, 'version': 3, 'receipt': str(RECEIPT), 'observation': receipt['observation']}, ensure_ascii=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--execute', action='store_true')
    args = parser.parse_args()
    if args.execute:
        execute()
    else:
        print('Pass --execute only for the explicit user authorization recorded in this file.')
