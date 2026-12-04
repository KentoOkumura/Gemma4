"""Record verified repair without racing the active conditional retry controller."""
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

REPORT = chain.ART / 'worker005_tokenizer_repair_20261023.json'


def main():
    report = json.loads(REPORT.read_text())
    assert report['phase'] == 'repair_prepared_retry_not_pushed'
    for filename, expected in (
        ('worker005_tokenizer_tests_20261023.log', '365 passed'),
        ('tokenizer_input_metadata_tests_20261023.log', '62 passed'),
        ('worker005_tokenizer_check_20261023.log', 'All checks passed!'),
        ('worker005_tokenizer_validate_20261023.log', 'experiment validation passed'),
    ):
        assert expected in (chain.ART / filename).read_text()
    api = KaggleApi(); api.authenticate()
    current = json.loads(chain.STATE.read_text())
    observations = {}
    for kind in [f'data_worker_{i:03d}' for i in range(1, 6)]:
        job = current['jobs'][kind]
        observations[kind] = chain.repair.remote_state(api, job['kernel'], job['version'])
        assert observations[kind]['latest_version'] == job['version']
    assert observations['data_worker_005']['version'] == 3
    assert observations['data_worker_005']['status']['status'] == 'ERROR'
    assert 'ERRORED_MOUNTING_DATASET' in observations['data_worker_005']['status']['failureMessage']
    state = json.loads(retries.STATE.read_text())
    pid = state['process_id']
    proc = Path('/proc') / str(pid)
    assert str(retries.__file__) in (proc / 'cmdline').read_bytes().decode().replace('\0', ' ')
    stopped = False
    try:
        for _ in range(180):
            if (proc / 'wchan').read_text().strip() == 'hrtimer_nanosleep' and not (proc / 'task' / str(pid) / 'children').read_text().strip():
                os.kill(pid, signal.SIGSTOP)
                stopped = True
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
            raise RuntimeError('State writer busy; do not alter metrics')
        state = json.loads(retries.STATE.read_text())
        retries.validate_resume(state)
        previous = copy.deepcopy(state['jobs'])
        assert {kind: job['version'] for kind, job in json.loads(chain.STATE.read_text())['jobs'].items()} == {kind: job['version'] for kind, job in current['jobs'].items()}
        locks = subprocess.run(['lslocks', '-o', 'PID,TYPE,MODE,PATH', '--noheadings'], capture_output=True, text=True, check=True).stdout
        held = [line.strip() for line in locks.splitlines() if str(chain.LOCK) in line or str(chain.ART / 'execution.lock') in line]
        assert len(held) == 2 and all(line.split()[0] == str(pid) for line in held)
        report.update(verified_at_jst=chain.now(), tests_passed=365, related_root_tests_passed=62,
            check_exp_passed=True, validate_exp_passed=True, remote_observations=observations,
            controller={'process_id': pid, 'cmdline': (proc / 'cmdline').read_bytes().decode().replace('\0', ' ').strip(), 'locks': held},
            kaggle_recovery_verified=False, new_processed_issues=0,
            failure_category='Kaggle_model_mount_before_notebook_code',
            cause_limit='Internal Kaggle mounting-service cause is not exposed; individual files of the same pinned models were readable.',
            condition_and_plan_unchanged=True)
        assert file_sha(chain.EXP / f'{chain.EXP.name}_data_worker_005.py') == report['candidate']['source_sha256']
        chain.repair.execution.save(REPORT, report)
        chain.repair.execution.record({'execution.corpus_parallel.worker005_tokenizer_repair': {
            'evidence': str(REPORT), 'phase': report['phase'], 'source_version': 3, 'candidate_version': 4,
            'tests_passed': 365, 'related_root_tests_passed': 62,
            'tokenizer_manifest_sha256': report['tokenizer_manifest_sha256'],
            'additional_retry_authorized': False, 'additional_retry_pushed': False,
            'other_worker_packages_unchanged': True, 'kaggle_recovery_verified': False,
        }})
        reference = '[005のモデル入力修復](artifacts/worker005_tokenizer_repair_20261023.json)'
        message = '005 v3のモデル入力接続失敗に対し、同じ固定版tokenizerだけを検証済み非公開Datasetへ分離する修正を完了。修正版v4は追加push承認待ち。他4本の実行と承認済み継続処理は維持。定期監視PAUSED'
        next_action = reference + 'を確認し、005だけの修正版v4を1回実行するか確認する。承認前の追加push・cancelは行わない。他4本の継続とversion別進捗は既存stateで確認する'
        chain.documents(message, next_action)
        notes = chain.EXP / 'SESSION_NOTES.md'
        detail = (f'- {chain.now()} {reference}: 元の固定model versionのtokenizer・設定8ファイルを個別取得し、'
            'private Datasetの全10ファイル（README・manifestを含む）で登録後のSHAを検証。語彙・特殊token・chat templateの既存検査を保持し、教師・分割・テスト条件を変更していない。'
            'test-exp 365件、metadata/Notebook準備62件、check-exp・validate-exp通過。他4本の送信本文SHA・metadataは元の承認内容と完全一致。'
            '固定bootstrap設定を同名の現行設定と誤比較する共通validatorの不具合も修正し、破損・欠損・無断変更を拒否するテストを追加。'
            '初回設定反映はその検証で中止して設定を復元し、修正後に反映。Kaggle実行はcancelせず、承認済み継続のstateを保持。'
            'Dataset登録直後の状態APIは403、再照会でreadyを確認。作成リクエストは計1回。005のKaggle復旧は未検証。\n\n')
        notes.write_text(notes.read_text().replace('## コマンドログ\n\n', '## コマンドログ\n\n' + detail, 1))
        result = chain.EXP / 'result.md'
        result.write_text(result.read_text().replace('## 実行証拠\n',
            '## 実行証拠\n\n- ' + reference + ': 005の反復失敗はコード開始前のKaggle model mount。個別ファイルAPIでは同じ固定版を取得できたため、教師生成に不要なモデル重みの接続を外した。Kaggle内部で接続が失敗した詳細原因は未確定であり、ファイル容量が原因と断定しない。修正版のKaggle実行前なので復旧・教師生成の成立も未確定。\n', 1))
        assert json.loads(retries.STATE.read_text())['jobs'] == previous
    finally:
        if stopped:
            os.kill(pid, signal.SIGCONT)
    print(json.dumps({'evidence': str(REPORT), 'controller_pid': pid, 'tests_passed': 365, 'additional_retry_pushed': False}, ensure_ascii=False))


if __name__ == '__main__':
    main()
