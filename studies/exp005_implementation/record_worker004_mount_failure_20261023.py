"""Record a pre-execution Kaggle mount failure and prepare, but do not push, v2."""
import copy
import json
from datetime import datetime
from zoneinfo import ZoneInfo

from kaggle.api.kaggle_api_extended import KaggleApi
import run_corpus_parallel_20261023 as chain
import run_environment_repair as repair


def main():
    from corpus_parallel import parallel_config_digest
    from data_pipeline import digest, file_sha
    with repair.execution.execution_lock(chain.LOCK), repair.execution.execution_lock(chain.ART / 'execution.lock'):
        state = json.loads(chain.STATE.read_text())
        assert state['phase'] == 'five_workers_started_controller_finished'
        before = copy.deepcopy(state['jobs'])
        observation = json.loads((chain.ART / 'corpus_parallel_observation_20261023.json').read_text())
        kind = 'data_worker_004'
        job = state['jobs'][kind]
        assert job['version'] == 1
        api = KaggleApi(); api.authenticate()
        remote = repair.remote_state(api, job['kernel'], 1)
        assert remote['latest_version'] == 1 and remote['status']['status'] == 'ERROR'
        reason = remote['status']['failureMessage']
        assert 'ERRORED_MOUNTING_DATASET' in reason and 'gemma-4-31b-it-qat-q4_0-unquantized/2' in reason
        assert not observation['jobs'][kind]['inventory']['output_inventory']['files']
        config = repair.execution.config()
        entry = config['external_data']['corpus_parallel']
        assert parallel_config_digest(config) == entry['consumer_config_sha256']
        assert state['jobs']['corpus_saved_v5']['phase'] == 'verified'
        proof_dir = chain.ART / 'corpus_parallel_saved_v1_20261023/artifacts/corpus_saved'
        assert file_sha(proof_dir / 'verification.json') == entry['verification_sha256']
        assert file_sha(proof_dir / 'partitions.json') == entry['partitions_sha256']
        partitions = json.loads((proof_dir / 'partitions.json').read_text())
        group = partitions['groups'][3]
        assert len(group['task_ids']) == 862 and digest(group['task_ids']) == group['task_ids_sha256']
        assert not set(group['task_ids']) & set(partitions['retained_tasks'])
        package = chain.EXP / 'kaggle' / kind / job['metadata']['code_file']
        old_package_sha = file_sha(package)
        metadata = chain.prepare(kind)
        assert metadata == job['metadata'], 'Retry would change remote inputs or runtime'
        package_sha = file_sha(package)
        assert package_sha == old_package_sha, 'Retry package differs from the original v1'
        receipt = {
            'at_jst': datetime.now(ZoneInfo('Asia/Tokyo')).isoformat(),
            'kind': kind, 'kernel': job['kernel'], 'failed_version': 1, 'remote': remote,
            'failure_category': 'kaggle_input_mount_before_notebook_execution',
            'python_traceback_present': False, 'new_teacher_tasks_processed': 0,
            'public_output_files': [], 'saved_base_preserved': state['jobs']['corpus_saved_v5']['proof'],
            'other_workers': {k: v['remote'] for k, v in observation['jobs'].items() if k.startswith('data_worker_') and k != kind},
            'controller_finished_normally': not observation['process']['exists'] and not observation['process']['os_locks'],
            'retry_candidate': {'version': 2, 'authorized': False, 'same_metadata_as_v1': True,
                                'same_package_as_v1': True, 'package_sha256': package_sha,
                                'assigned_issues': 862, 'task_ids_sha256': group['task_ids_sha256'],
                                'source_sha256': file_sha(chain.EXP / (chain.EXP.name + '_' + kind + '.py'))},
            'additional_push_performed': False, 'recurring_automation': 'PAUSED',
        }
        path = chain.ART / 'worker004_mount_failure_20261023.json'
        repair.execution.save(path, receipt)
        job.update(phase='failed', observation=remote, failure_category=receipt['failure_category'],
                   retry_authorized=False, failure_evidence=str(path))
        assert all(state['jobs'][k] == row for k, row in before.items() if k != kind)
        chain.save(state, phase='workers_active_with_failure', failure_evidence=str(path))
        repair.execution.record({
            'execution.jobs.data_worker_004.1.outcome': 'failed',
            'execution.jobs.data_worker_004.1.failure_category': receipt['failure_category'],
            'execution.jobs.data_worker_004.1.failure_message': reason,
            'execution.corpus_parallel.phase': state['phase'],
            'execution.corpus_parallel.failure_evidence': str(path),
            'execution.corpus_parallel.worker004_retry_authorized': False,
        }, status='running')
        chain.documents('保存出力の全ファイル検証と5本の初回開始は成立。004 v1はKaggle側のモデル入力マウントでコード開始前に失敗し、同じ条件のv2を準備済み・追加push承認待ち。他4本はRUNNING表示で新規件数は未確認。単発起動処理は正常終了、定期監視PAUSED',
                        '004のみ同条件v2を1回再実行する承認を確認する。失敗証拠は[004の調査](artifacts/worker004_mount_failure_20261023.json)。保存済み基準分と他4本を維持し、重複pushを行わない')
        print(json.dumps(receipt, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
