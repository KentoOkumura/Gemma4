"""Record version-specific observation without dispatching or changing retry jobs."""

import hashlib
import json
import os
import re
import signal
import subprocess
import time
from pathlib import Path

import run_corpus_parallel_20261023 as chain
import run_partition_retries_20261023 as retries


def main():
    path = chain.ART / 'worker003_failure_observation_20261023.json'
    report = json.loads(path.read_text())
    versions = {row['version']: row for row in report['version_recheck']}
    assert versions[1]['version_status']['status'] == 'ERROR'
    assert versions[2]['version_status']['status'] == 'RUNNING'
    assert versions[2]['latest_version'] == 2
    failure = report['prior_retry']['source_failure']
    source_log = Path(failure['log_path'])
    assert hashlib.sha256(source_log.read_bytes()).hexdigest() == failure['log_sha256']
    assert 'ValueError: corpus_partition_config_mismatch' in source_log.read_text()
    assert report['current_log']['dependency_install_completed']
    assert not report['current_log']['traceback_seen']
    state = json.loads(retries.STATE.read_text())
    pid = state['process_id']
    proc = Path('/proc') / str(pid)
    assert str(retries.__file__) in (proc / 'cmdline').read_bytes().decode().replace('\0', ' ')
    stopped = False
    try:
        for _ in range(180):
            children = proc / 'task' / str(pid) / 'children'
            if (proc / 'wchan').read_text().strip() == 'hrtimer_nanosleep' and not children.read_text().strip():
                os.kill(pid, signal.SIGSTOP)
                stopped = True
                for _ in range(100):
                    if re.search(r'^State:\s+T', (proc / 'status').read_text(), re.M):
                        break
                    time.sleep(0.01)
                else:
                    raise RuntimeError('Unable to quiesce local record writer')
                assert not children.read_text().strip()
                break
            time.sleep(0.25)
        else:
            raise RuntimeError('Record writer busy')
        retry_bytes = retries.STATE.read_bytes()
        chain_bytes = chain.STATE.read_bytes()
        assert json.loads(chain_bytes)['jobs']['data_worker_003']['version'] == 2
        locks = subprocess.run(['lslocks', '-o', 'PID,TYPE,MODE,PATH', '--noheadings'],
                               capture_output=True, text=True, check=True).stdout
        held = [line.strip() for line in locks.splitlines()
                if str(chain.LOCK) in line or str(chain.ART / 'execution.lock') in line]
        assert len(held) == 2 and all(line.split()[0] == str(pid) for line in held)
        report['recorded_at_jst'] = chain.now()
        report['controller'] = {'process_id': pid, 'locks': held, 'children': [],
                                'worker_states_unchanged': True}
        report['assessment'] = 'v1 failed before tasks; previously authorized corrected v2 already started; v2 task progress not yet verified.'
        chain.repair.execution.save(path, report)
        chain.repair.execution.record({'execution.jobs.data_worker_003.2.failure_report_recheck': {
            'evidence': str(path), 'at_jst': report['version_recheck_at_jst'],
            'remote_status': 'RUNNING', 'code_started': True,
            'dependency_install_completed': True, 'new_processed_issues': None,
            'previous_failed_version': 1, 'additional_push_performed': False,
        }})
        ref = '[003のversion別照合](artifacts/worker003_failure_observation_20261023.json)'
        chain.documents(
            '003はv1の設定照合失敗後、既存承認に基づくv2が12:37 JSTに開始済み。v2の依存パッケージ導入完了を確認し、新規課題件数は未確認。005 v4は入力検証済み。他の実行・承認済み継続を維持。定期監視PAUSED',
            ref + 'と005 v4の実行証拠を参照し、最新versionの分割照合・新規課題件数を確認する。003・005の追加retryは新たな承認なしに行わない',
        )
        notes = chain.EXP / 'SESSION_NOTES.md'
        entry = (f'- {chain.now()} {ref}: v1指定APIはERROR、原因は保存ログの'
                 '`corpus_partition_config_mismatch`。12:37:29 JSTの承認済みv2開始記録を照合。'
                 '13:06 JSTのv2指定APIはRUNNING、起動ログ・公式wheel41ファイル検証・導入完了を確認。'
                 '課題処理件数と教師生成の成立は未確認。ログ取得終了コード124は取得時間制限。'
                 '今回の追加push・cancelなし。継続PIDとOSロック2本、全workerのstate保持を確認。\n\n')
        notes.write_text(notes.read_text().replace('## コマンドログ\n\n', '## コマンドログ\n\n' + entry, 1))
        assert retries.STATE.read_bytes() == retry_bytes
        assert chain.STATE.read_bytes() == chain_bytes
    finally:
        if stopped:
            os.kill(pid, signal.SIGCONT)
    print(json.dumps({'evidence': str(path), 'controller_pid': pid,
                      'controller_resumed': True, 'no_push_or_cancel': True}, ensure_ascii=False))


if __name__ == '__main__':
    main()
