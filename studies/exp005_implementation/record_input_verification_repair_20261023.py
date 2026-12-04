"""Record repaired startup checks and a fresh response from the replacement reader."""

import hashlib
import json
import os
import re
import signal
import subprocess
import time
from datetime import datetime
from pathlib import Path

from kaggle.api.kaggle_api_extended import KaggleApi

import run_partition_retries_20261023 as retries
from api_deadline import read_with_deadline
from corpus_parallel import parallel_config_digest
from recover_retry_read_wait_20261023 import REPORT, lock_rows

chain = retries.chain


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    report = json.loads(REPORT.read_text())
    state = json.loads(retries.STATE.read_text())
    config = retries.repair.execution.config()
    assert parallel_config_digest(config) == config['external_data']['corpus_parallel']['consumer_config_sha256']
    pid = state['process_id']
    assert pid != report['before']['pid']
    proc = Path('/proc') / str(pid)
    assert str(Path(retries.__file__).resolve()) in (proc / 'cmdline').read_bytes().decode().replace('\0', ' ')
    assert json.loads(chain.STATE.read_text())['jobs'] == report['before']['current_jobs']
    for kind, before in report['before']['retry_jobs'].items():
        current = state['jobs'][kind]
        assert current['phase'] == before['phase'] and current['push_attempted'] == before['push_attempted']
        assert current['source_version'] == before['source_version'] and current['target_version'] == before['target_version']
        if current['phase'] == 'waiting_for_source_end':
            assert datetime.fromisoformat(current['last_source_observation']['at']) > datetime.fromisoformat(report['restarted_at_jst'])
    api = KaggleApi()
    api.authenticate()
    remote = {}
    for kind, job in report['before']['current_jobs'].items():
        if not kind.startswith('data_worker_'):
            continue
        remote[kind] = read_with_deadline(
            lambda: retries.repair.remote_state(api, job['kernel'], job['version']),
            state['read_timeout_seconds'])
    stopped = False
    try:
        # Pause only at the local sleep boundary while updating shared records.
        for _ in range(50):
            if (proc / 'wchan').read_text().strip() == 'hrtimer_nanosleep':
                os.kill(pid, signal.SIGSTOP)
                stopped = True
                break
            time.sleep(0.2)
        assert stopped, 'No idle record boundary; leave the live controller untouched'
        for _ in range(100):
            if re.search(r'^State:\s+T', (proc / 'status').read_text(), re.M):
                break
            time.sleep(0.01)
        else:
            raise RuntimeError('Cannot quiesce local record writer')
        assert not (proc / 'task' / str(pid) / 'children').read_text().strip()
        state_bytes, chain_bytes = retries.STATE.read_bytes(), chain.STATE.read_bytes()
        state = json.loads(state_bytes)
        assert state['active_read'] is None and state['last_read']['outcome'] == 'success'
        locks = lock_rows()
        assert len(locks) == 2 and all(row.split()[0] == str(pid) for row in locks)
        metrics = json.loads((chain.EXP / 'metrics.json').read_text())
        assert metrics['evidence']['execution']['runner']['process_id'] == pid
        report.update(recorded_at_jst=chain.now(), recovered=True,
            after={'process_id': pid, 'locks': locks, 'state_at_jst': state['at_jst'],
                   'active_read': state['active_read'], 'last_read': state['last_read'],
                   'read_timeout_seconds': state['read_timeout_seconds'], 'current_remote_versions': remote,
                   'retry_authorizations_unchanged': True, 'current_jobs_unchanged': True,
                   'children': []},
            implementation={
                'dependency_roots': len(config['external_data']['dependency_dirs']),
                'discovery': 'Try planned notebook paths, then share one full-input manifest index',
                'hash_reuse': 'Read-only mounted inputs only, guarded by device/inode/size/mtime/ctime; writable files always rehashed',
                'progress_file_interval': config['runtime']['checkpoint_progress_interval_files'],
                'progress_time_interval_seconds': config['runtime']['kaggle_log_retry_seconds'],
                'consumer_config_sha256': parallel_config_digest(config),
                'kaggle_speedup_measured': False,
                'runtime_inputs_or_scientific_conditions_changed': False,
                'candidate_execution_requires_separate_retry_authorization': True,
            },
            source_sha256={str(path.relative_to(chain.EXP.parents[1])): sha(path) for path in [
                chain.EXP / 'dependency_inputs.py', chain.EXP / 'environment_repair.py',
                chain.EXP / 'training.py', chain.EXP / 'api_deadline.py', Path(retries.__file__),
                Path(__file__).with_name('build_input_verification_candidates_20261023.py')]})
        retries.repair.execution.save(REPORT, report)
        retries.repair.execution.record({'execution.corpus_parallel.input_verification_repair_20261023': {
            'evidence': str(REPORT), 'candidate_build': report['candidate_build'],
            'recorded_at_jst': report['recorded_at_jst'], 'tests_passed': report['tests_passed'],
            'controller_recovered': True, 'process_id': pid, 'read_timeout_seconds': state['read_timeout_seconds'],
            'existing_worker_versions_unchanged': True, 'new_candidate_push_performed': False,
            'kaggle_speedup_measured': False}})
        ref = '[入力検証と状態照会の修復記録](artifacts/input_verification_repair_20261023.json)'
        message = ('入力探索の共有・読み取り専用入力のSHA再利用・進捗ログを5本の候補へ実装し、'
                   f'{report["tests_passed"]}件のテストとcheck-expを通過。候補はKaggle未反映。'
                   f'応答待ちのローカル処理はPID{pid}で復帰し、120秒の照会上限・両OSロック・新しい応答を確認。'
                   '既存5本のversionと再実行承認を維持。定期監視PAUSED')
        chain.documents(message, ref + 'を参照する。候補の実行は追加retryの承認後に行う。'
                        '既存の条件付き再実行は元のパッケージと対象version・失敗原因・回数制限を維持する。'
                        '入力検証・API応答の復旧を課題処理の進捗と扱わない')
        assert retries.STATE.read_bytes() == state_bytes and chain.STATE.read_bytes() == chain_bytes
    finally:
        if stopped:
            os.kill(pid, signal.SIGCONT)
    print(json.dumps({'evidence': str(REPORT), 'process_id': pid, 'tests_passed': report['tests_passed'],
                      'remote_versions': remote, 'controller_resumed': True}, ensure_ascii=False))


if __name__ == '__main__':
    main()
