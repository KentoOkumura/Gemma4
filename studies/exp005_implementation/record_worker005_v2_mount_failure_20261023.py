"""Record the failed mount and validate the identical v3 candidate, without dispatch."""
import json
import subprocess
from pathlib import Path

import run_corpus_parallel_20261023 as chain
import run_environment_repair as repair


def main():
    from corpus_parallel import parallel_config_digest
    from data_pipeline import digest, file_sha

    kind = 'data_worker_005'
    observations = json.loads((chain.ART / 'teacher_worker005_v2_remote_20261023.json').read_text())
    remote = next(row for row in observations['observations'] if row['kind'] == kind)
    assert remote['version'] == remote['latest_version'] == 2
    assert remote['version_status']['status'] == 'ERROR'
    reason = remote['version_status']['failureMessage']
    assert 'ERRORED_MOUNTING_DATASET' in reason
    assert 'gemma-4-31b-it-qat-q4_0-unquantized/2' in reason
    assert not remote['output_inventory']['files'] and not remote['output_inventory']['has_more']
    state = json.loads(chain.STATE.read_text())
    retry_path = chain.ART / 'corpus_partition_retries_20261023.json'
    retries = json.loads(retry_path.read_text())
    job = state['jobs'][kind]
    attempted = retries['jobs'][kind]
    assert job['version'] == attempted['version'] == 2 and attempted['push_attempted']
    config = repair.execution.config()
    entry = config['external_data']['corpus_parallel']
    assert parallel_config_digest(config) == entry['consumer_config_sha256']
    proof_dir = chain.ART / 'corpus_parallel_saved_v1_20261023/artifacts/corpus_saved'
    assert file_sha(proof_dir / 'verification.json') == entry['verification_sha256']
    assert file_sha(proof_dir / 'partitions.json') == entry['partitions_sha256']
    partitions = json.loads((proof_dir / 'partitions.json').read_text())
    group = partitions['groups'][4]
    assert len(group['task_ids']) == 862 and digest(group['task_ids']) == group['task_ids_sha256']
    assert not set(group['task_ids']) & set(partitions['retained_tasks'])
    source = chain.EXP / (chain.EXP.name + '_' + kind + '.py')
    package = chain.EXP / 'kaggle' / kind / job['metadata']['code_file']
    assert file_sha(source) == attempted['fixed_source_sha256']
    assert file_sha(package) == attempted['package_sha256']
    log = chain.ART / 'kaggle_data_worker_005_v2_failure_20261023.log'
    assert 'Traceback' not in log.read_text() and 'task_result' not in log.read_text()
    pid = retries['process_id']
    locks = subprocess.run(['lslocks', '-o', 'PID,TYPE,MODE,PATH', '--noheadings'], capture_output=True, text=True, check=True).stdout
    previous = json.loads((chain.ART / 'worker004_mount_failure_20261023.json').read_text())
    receipt = {
        'at_jst': chain.now(), 'kind': kind, 'kernel': job['kernel'], 'failed_version': 2,
        'remote': remote, 'failure_category': 'kaggle_input_mount_before_notebook_execution',
        'notebook_code_started': False, 'new_teacher_tasks_processed': 0, 'new_teacher_examples': 0,
        'log_path': str(log), 'log_sha256': file_sha(log), 'notebook_log_events_observed': 0,
        'same_failure_class_as_worker004_v1': previous['failure_category'] == 'kaggle_input_mount_before_notebook_execution',
        'previous_config_fix_exercised': False,
        'saved_base_preserved': state['jobs']['corpus_saved_v5']['proof'],
        'other_workers': [row for row in observations['observations'] if row['kind'] != kind],
        'controller': {'process_id': pid, 'exists': Path('/proc', str(pid)).exists(),
            'locks': [line.strip() for line in locks.splitlines() if str(chain.LOCK) in line or '/execution.lock' in line],
            'retry_state': str(retry_path), 'retry_state_is_dispatch_history_not_current_run_status': True},
        'active_controller_state_mutated': False, 'additional_push_performed': False,
        'recurring_automation': 'PAUSED',
        'retry_candidate': {'version': 3, 'authorized': False, 'assigned_issues': 862,
            'package_sha256': file_sha(package), 'source_sha256': file_sha(source),
            'task_ids_sha256': group['task_ids_sha256'], 'validation_complete': False},
    }
    path = chain.ART / 'worker005_v2_mount_failure_20261023.json'
    repair.execution.save(path, receipt)
    # Do not overwrite state files owned by the live retry controller.
    repair.execution.record({
        'execution.jobs.data_worker_005.2.outcome': 'failed',
        'execution.jobs.data_worker_005.2.failure_category': receipt['failure_category'],
        'execution.jobs.data_worker_005.2.failure_message': reason,
        'execution.jobs.data_worker_005.2.failure_evidence': str(path),
        'execution.jobs.data_worker_005.2.latest_observation': remote,
        'execution.corpus_parallel.worker005_failure_evidence': str(path),
        'execution.corpus_parallel.worker005_additional_retry_authorized': False,
    }, status='running')
    metadata = chain.prepare(kind)
    assert metadata == job['metadata']
    assert file_sha(package) == receipt['retry_candidate']['package_sha256']
    repair.execution.command(['uv', 'run', 'python', 'scripts/validate_kaggle_metadata.py', '--package-dir', str(package.parent)])
    receipt['retry_candidate'].update(same_metadata_as_v2=True, same_package_as_v2=True, validation_complete=True)
    repair.execution.save(path, receipt)
    message = ('005 v2はKaggle側のモデル入力接続でコード開始前に失敗。前回の設定照合修正は未実行。'
               '同一条件v3のパッケージ検証済み・追加push承認待ち。他4本はRUNNING表示で、'
               '承認済みの終了・原因確認後の各1回再実行を継続。定期監視PAUSED')
    chain.documents(message, '005 v3の1回再実行には追加承認が必要。'
                    '[005 v2の失敗証拠](artifacts/worker005_v2_mount_failure_20261023.json)を参照する。')
    notes = chain.EXP / 'SESSION_NOTES.md'
    text = notes.read_text()
    text = text.replace('## コマンドログ\n', '## コマンドログ\n\n- ' + chain.now()
        + ' [005 v2の失敗証拠](artifacts/worker005_v2_mount_failure_20261023.json): version指定APIのモデル入力接続失敗・公開出力0件・Notebookログ0件を照合。'
        + '保存済み908課題・447教師例の証拠と分割SHAを維持し、v2と同じソース・送信パッケージ・metadataを検証。'
        + '実行中controllerのstateは変更せず、metricsの005 v2に失敗を記録。追加push・cancelなし。\n', 1)
    notes.write_text(text)
    print(json.dumps({'evidence': str(path), 'at_jst': receipt['at_jst'], 'retry_candidate': receipt['retry_candidate'],
                      'controller': receipt['controller']}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
