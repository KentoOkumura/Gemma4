"""Record v4 startup evidence; no dispatch, cancellation, or large output download."""
import copy
import json
import os
import re
import signal
import subprocess
import time
from pathlib import Path

from kaggle.api.kaggle_api_extended import KaggleApi
import run_corpus_parallel_20261023 as chain
import run_partition_retries_20261023 as retries
from data_pipeline import file_sha

ART = chain.ART
RECEIPT = ART / 'worker005_v4_retry_20261023.json'
LOG = ART / 'kaggle_data_worker_005_v4_start_20261023.log'


def main():
    receipt = json.loads(RECEIPT.read_text())
    assert receipt['version'] == 4 and receipt['metadata_verified']
    api = KaggleApi(); api.authenticate()
    remote = chain.repair.remote_state(api, receipt['kernel'], 4)
    assert remote['latest_version'] == remote['version'] == 4
    events = []
    for line in LOG.read_text().splitlines():
        if line.startswith('{'):
            try:
                events.append(json.loads(line))
            except ValueError:
                pass
    checked = [e for e in events if e.get('stage') == 'teacher_tokenizer_input_verified']
    assert checked and all(e == checked[0] for e in checked)
    fix = json.loads((ART / 'worker005_tokenizer_repair_20261023.json').read_text())
    assert checked[0]['manifest_sha256'] == fix['tokenizer_manifest_sha256'] and checked[0]['verified_file_count'] == 8
    state = json.loads(retries.STATE.read_text())
    pid = state['process_id']; proc = Path('/proc') / str(pid)
    stopped = False
    try:
        for _ in range(180):
            if (proc / 'wchan').read_text().strip() == 'hrtimer_nanosleep' and not (proc / 'task' / str(pid) / 'children').read_text().strip():
                os.kill(pid, signal.SIGSTOP); stopped = True
                for _ in range(100):
                    if re.search(r'^State:\s+T', (proc / 'status').read_text(), re.M):
                        break
                    time.sleep(0.01)
                else:
                    raise RuntimeError('Unable to quiesce local state writer')
                assert not (proc / 'task' / str(pid) / 'children').read_text().strip()
                break
            time.sleep(0.25)
        else:
            raise RuntimeError('State writer busy')
        previous = json.loads(retries.STATE.read_text())['jobs']
        locks = subprocess.run(['lslocks', '-o', 'PID,TYPE,MODE,PATH', '--noheadings'], capture_output=True, text=True, check=True).stdout
        held = [line.strip() for line in locks.splitlines() if str(chain.LOCK) in line or str(ART / 'execution.lock') in line]
        assert len(held) == 2 and all(line.split()[0] == str(pid) for line in held)
        observation = {'at_jst': chain.now(), 'remote': remote, 'log_path': str(LOG), 'log_sha256': file_sha(LOG),
            'log_reader_exit_code': 124, 'input_connection_verified': True, 'tokenizer_file_verification': checked[0],
            'duplicate_verification_event_count': len(checked), 'new_task_result_events': sum(e.get('stage') == 'task_result' for e in events),
            'corpus_partition_verified': any(e.get('stage') == 'corpus_partition_verified' for e in events),
            'controller': {'process_id': pid, 'locks': held, 'other_worker_retry_state_preserved': True},
            'further_retry_authorized': False}
        receipt['post_start_verification'] = observation
        chain.repair.execution.save(RECEIPT, receipt)
        current = json.loads(chain.STATE.read_text()); others = copy.deepcopy(current['jobs'])
        current['jobs']['data_worker_005'].update(observation=remote, tokenizer_input_verified=True, startup_evidence=str(RECEIPT))
        assert all(current['jobs'][key] == value for key, value in others.items() if key != 'data_worker_005')
        chain.save(current)
        chain.repair.execution.record({'execution.jobs.data_worker_005.4.startup_verification': observation,
            'execution.corpus_parallel.worker005_tokenizer_repair.input_connection_verified': True})
        chain.documents('005 v4のKaggle起動と固定版tokenizer全8ファイルのSHA検証を確認し、依存パッケージ準備へ進行。課題処理件数はまだ未確認。他4本の実行・承認済み継続は維持。定期監視PAUSED',
            '[005 v4の実行証拠](artifacts/worker005_v4_retry_20261023.json)を参照し、今後のtokenizer互換性検査・分割照合・新規課題件数を確認する。追加retryは行わない')
        notes = chain.EXP / 'SESSION_NOTES.md'
        entry = (f'- {chain.now()} 005 v4の入力接続修復を起動ログで確認。manifest SHAと8ファイル検証が固定入力の値と一致し、公式wheelの検証へ進んだ。'
            '同じ8ファイルの検証呼び出しが生成時の整形後判定により2回入っていたが、同じファイルを再照合するだけで課題処理・tokenizerロードは増えない。'
            '8件を二重加算せず記録し、今後の生成処理をASTによる重複防止へ修正した。実行中v4のsource・Notebookは送信時の内容を維持。'
            'ログ取得の終了コード124は45秒の取得制限で、Kaggleの停止ではない。\n\n')
        notes.write_text(notes.read_text().replace('## コマンドログ\n\n', '## コマンドログ\n\n' + entry, 1))
        assert json.loads(retries.STATE.read_text())['jobs'] == previous
    finally:
        if stopped:
            os.kill(pid, signal.SIGCONT)
    print(json.dumps(observation, ensure_ascii=False))


if __name__ == '__main__':
    main()
