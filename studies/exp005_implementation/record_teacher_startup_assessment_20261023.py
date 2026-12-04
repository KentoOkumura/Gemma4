"""Save observed startup limits; keep remote executions and retry authorizations intact."""

import hashlib
import json
import os
import re
import signal
import subprocess
import time
from pathlib import Path

import yaml

import run_corpus_parallel_20261023 as chain
import run_partition_retries_20261023 as retries


def main():
    path = chain.ART / 'teacher_startup_assessment_20261023T1535.json'
    report = json.loads(path.read_text())
    assert len(report['jobs']) == 5
    assert all(row['log_version_verified'] and row['package_install_complete']
               and row['task_results_observed'] == 0 for row in report['jobs'])
    config = yaml.safe_load((chain.EXP / 'config.yaml').read_text())
    old_three = ['data_worker_001', 'data_worker_002', 'data_worker_004']
    fix_path = chain.ART / 'teacher_partition_config_repair_20261023.json'
    fix = json.loads(fix_path.read_text())
    assert fix['all_five_workers_reproduced_before_fix']
    report['assessment'] = {
        'task_progress_confirmed': False, 'remote_compute_stopped_confirmed': False,
        'attention_required': True,
        'setup_order': ['install_offline_wheels', 'external_input_view',
                        'verified_dependency_roots', 'attach_verified_repair_inputs',
                        'verify_input_manifest', 'verify_tokenizers', 'select_corpus_partition'],
        'dependency_input_root_count': len(config['external_data']['dependency_dirs']),
        'all_dependency_roots_read_and_hashed_before_partition_selection': True,
        'dependency_verification_incremental_logs_present': False,
        'code_path_is_inference_not_runtime_stack_trace': True,
        'workers_still_using_known_broken_partition_check': old_three,
        'known_failure_evidence': str(fix_path),
        'recommended_next_change': 'Add bounded per-root/per-file progress to input verification and avoid redundant verification without weakening SHA coverage; request authorization before cancelling or retrying active workers.',
    }
    previous003 = json.loads((chain.ART / 'worker003_failure_observation_20261023.json').read_text())
    for row in report['jobs']:
        row['actual_processed_issues'] = None
        if row['kind'] == 'data_worker_003':
            row['same_log_sha_as_1306'] = row['log_sha256'] == previous003['current_log']['sha256']
        for comparison in row['prior_log_comparison']:
            previous = Path(comparison['path']).read_bytes()
            comparison['same_log_sha'] = row['log_sha256'] == hashlib.sha256(previous).hexdigest()

    state = json.loads(retries.STATE.read_text())
    retries.validate_resume(state)
    pid = state['process_id']
    proc = Path('/proc') / str(pid)
    assert str(retries.__file__) in (proc / 'cmdline').read_bytes().decode().replace('\0', ' ')
    assert not (proc / 'task' / str(pid) / 'children').read_text().strip()
    assert (proc / 'wchan').read_text().strip() in {'wait_woken', 'hrtimer_nanosleep'}
    stopped = False
    try:
        os.kill(pid, signal.SIGSTOP)
        stopped = True
        for _ in range(100):
            if re.search(r'^State:\s+T', (proc / 'status').read_text(), re.M):
                break
            time.sleep(0.01)
        else:
            raise RuntimeError('Unable to quiesce local record writer')
        assert not (proc / 'task' / str(pid) / 'children').read_text().strip()
        retry_bytes, chain_bytes = retries.STATE.read_bytes(), chain.STATE.read_bytes()
        retries.validate_resume(json.loads(retry_bytes))
        assert all(json.loads(chain_bytes)['jobs'][row['kind']]['version'] == row['version']
                   for row in report['jobs'])
        locks = subprocess.run(['lslocks', '-o', 'PID,TYPE,MODE,PATH', '--noheadings'],
                               capture_output=True, text=True, check=True).stdout
        held = [line.strip() for line in locks.splitlines()
                if str(chain.LOCK) in line or str(chain.ART / 'execution.lock') in line]
        assert len(held) == 2 and all(line.split()[0] == str(pid) for line in held)
        report['process']['last_state_updated_at_jst'] = json.loads(retry_bytes)['at_jst']
        report['process']['no_response_progress_observed'] = True
        report['process']['restart_performed'] = False
        report['process']['socket_wait_inferred'] = True
        report['recorded_at_jst'] = chain.now()
        chain.repair.execution.save(path, report)
        chain.repair.execution.record({'execution.corpus_parallel.startup_assessment_20261023T1535': {
            'evidence': str(path), 'observed_at_jst': report['at_jst'],
            'current_versions': {row['kind']: row['version'] for row in report['jobs']},
            'task_progress_confirmed': False, 'remote_compute_stopped_confirmed': False,
            'attention_required': True, 'controller_state_stale': True,
            'additional_push_or_cancel_performed': False,
        }})
        ref = '[5本の初期化再照合](artifacts/teacher_startup_assessment_20261023T1535.json)'
        message = '5本ともパッケージ導入後の課題結果は未確認。001・002・004は設定照合の既知不具合を含む旧実行で、003 v2・005 v4は修正版。ローカル継続処理も状態更新が止まり応答待ちの疑い。停止確定ではなく進捗未確認として保持。定期監視PAUSED'
        chain.documents(message, ref + 'に基づき、入力検証の進捗ログと重複検証を見直す。既存ジョブのcancel・追加retryは行わず、ロックを保持する継続処理の多重起動を避ける')
        assert retries.STATE.read_bytes() == retry_bytes and chain.STATE.read_bytes() == chain_bytes
    finally:
        if stopped:
            os.kill(pid, signal.SIGCONT)
    print(json.dumps({'evidence': str(path), 'dependency_roots': report['assessment']['dependency_input_root_count'],
                      'process_id': pid, 'controller_resumed': True,
                      'worker_summary': [{'kind': row['kind'], 'version': row['version'],
                                          'elapsed_minutes': round(row['elapsed_since_push_minutes'], 1),
                                          'same_log_as_previous': [item['same_log_sha'] for item in row['prior_log_comparison']],
                                          'same_log_sha_as_1306': row.get('same_log_sha_as_1306')}
                                         for row in report['jobs']]}, ensure_ascii=False))


if __name__ == '__main__':
    main()
