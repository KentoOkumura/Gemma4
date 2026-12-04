"""Record the failed setup and prepare fixed packages without any remote mutation."""
import copy
import json
import re
from datetime import datetime
from zoneinfo import ZoneInfo

import run_corpus_parallel_20261023 as chain
import run_environment_repair as repair


def main():
    from corpus_parallel import parallel_config_digest
    from data_pipeline import file_sha
    with repair.execution.execution_lock(chain.LOCK), repair.execution.execution_lock(chain.ART / 'execution.lock'):
        state = json.loads(chain.STATE.read_text())
        before = copy.deepcopy(state['jobs'])
        observation = json.loads((chain.ART / 'corpus_parallel_observation_20261023.json').read_text())
        failed = observation['jobs']['data_worker_005']
        assert failed['version'] == 1 and failed['remote']['status']['status'] == 'ERROR'
        log_path = chain.ART / 'kaggle_data_worker_005_v1_failure_20261023.log'
        log = log_path.read_text()
        assert 'ValueError: corpus_partition_config_mismatch' in log
        assert '"stage": "task_result"' not in log
        assert '"stage": "corpus_partition_verified"' not in log
        inventory = failed['inventory']['output_inventory']
        assert not inventory['has_more']
        assert not any(row['fileName'].startswith('artifacts/corpus/') for row in inventory['files'])
        config = repair.execution.config()
        entry = config['external_data']['corpus_parallel']
        assert parallel_config_digest(config) == entry['consumer_config_sha256']
        proof_dir = chain.ART / 'corpus_parallel_saved_v1_20261023/artifacts/corpus_saved'
        assert file_sha(proof_dir / 'verification.json') == entry['verification_sha256']
        assert file_sha(proof_dir / 'input_manifest.json') == entry['plan']['source_manifest_sha256']
        assert file_sha(proof_dir / 'partitions.json') == entry['partitions_sha256']
        checks = {name: str(chain.ART / filename) for name, filename in {
            'regression_before': 'partition_config_regression_before_20261023.log',
            'check_exp': 'partition_config_repair_check_20261023.log',
            'test_exp': 'partition_config_repair_tests_20261023.log',
            'validate_exp': 'partition_config_repair_validate_20261023.log',
            'build': 'partition_config_repair_build_20261023.log',
        }.items()}
        assert '329 passed' in (chain.ART / 'partition_config_repair_tests_20261023.log').read_text()
        assert 'All checks passed' in (chain.ART / 'partition_config_repair_check_20261023.log').read_text()
        assert 'already formatted' in (chain.ART / 'partition_config_repair_check_20261023.log').read_text()
        path = chain.ART / 'teacher_partition_config_repair_20261023.json'
        candidates = {}
        for kind, job in state['jobs'].items():
            if not kind.startswith('data_worker_'):
                continue
            package = chain.EXP / 'kaggle' / kind / job['metadata']['code_file']
            candidates[kind] = {
                'kernel': job['kernel'], 'source_version': job['version'],
                'target_version': job['version'] + 1, 'authorized': False,
                'previous_package_sha256': file_sha(package),
                'fixed_source_sha256': file_sha(chain.EXP / (chain.EXP.name + '_' + kind + '.py')),
                'observation': observation['jobs'][kind]['remote'],
            }
        receipt = {
            'at_jst': datetime.now(ZoneInfo('Asia/Tokyo')).isoformat(),
            'failed_kind': 'data_worker_005', 'failed_version': 1,
            'failure': 'corpus_partition_config_mismatch',
            'classification': 'implementation_config_checked_after_runtime_path_resolution',
            'log_path': str(log_path), 'log_sha256': file_sha(log_path),
            'output_inventory': inventory, 'new_processed_issues': 0, 'new_teacher_examples': 0,
            'assigned_issues': 862,
            'retained_base': state['jobs']['corpus_saved_v5']['proof'],
            'all_five_workers_reproduced_before_fix': True,
            'fix': 'Validate and deep-copy declared configuration before setup; use that copy for partition provenance verification. Runtime config still resolves the same verified files.',
            'checks': checks, 'tests_passed': 329, 'setup_regressions_added': 10,
            'condition_and_plan_sha_unchanged': True, 'retry_candidates': candidates,
            'remote_mutation_performed': False, 'recurring_automation': 'PAUSED',
        }
        repair.execution.save(path, receipt)
        state['jobs']['data_worker_005'].update(
            phase='failed', observation=failed['remote'],
            failure_category=receipt['classification'], failure_evidence=str(path),
            new_processed_issues=0, retry_authorized=False,
        )
        assert all(state['jobs'][kind] == job for kind, job in before.items() if kind != 'data_worker_005')
        chain.save(state, phase='workers_active_with_config_failure', shared_config_failure_evidence=str(path))
        repair.execution.record({
            'execution.corpus_parallel.phase': state['phase'],
            'execution.corpus_parallel.config_repair_evidence': str(path),
            'execution.jobs.data_worker_005.1.outcome': 'failed',
            'execution.jobs.data_worker_005.1.failure_category': receipt['classification'],
            'execution.jobs.data_worker_005.1.failure_evidence': str(path),
            'execution.jobs.data_worker_005.1.new_processed_issues': 0,
        }, status='running')
        ref = '[005の失敗と修正](artifacts/teacher_partition_config_repair_20261023.json)'
        message = '005 v1は初期化後の設定照合不具合で課題処理前に失敗。5本共通の修正と329件のテスト・check-exp・validate-expが完了。保存済み成果と他4本の実行を保持し、追加retryは未承認。' + ref + '。'
        next_action = '修正版の追加実行についてユーザー判断を待つ。他4本も同じ不具合を持つが、実行中のcancelは行わない。定期監視PAUSED。' + ref + '。'
        readme = chain.EXP / 'README.md'
        readme.write_text(re.sub(r'^- 次:.*$', '- 次: ' + next_action, readme.read_text(), count=1, flags=re.M))
        notes = chain.EXP / 'SESSION_NOTES.md'
        text = re.sub(r'(## 現在の作業\n).*?(?=\n## )', r'\1\n- ' + message + '\n', notes.read_text(), count=1, flags=re.S)
        text = re.sub(r'(## 次のアクション\n).*?(?=\n## |\Z)', r'\1\n' + next_action + '\n', text, count=1, flags=re.S)
        text = text.replace('## コマンドログ\n\n', '## コマンドログ\n\n- ' + receipt['at_jst'] + ' ' + message + '初期化によるwheelhouse・override・dependency_dirsの変更を不正な設定変更と誤認していた。元の設定をdeep-copyし、初期化前と分割照合時の両方でSHAを検証する。教師・分割・テスト条件の変更なし。\n\n', 1)
        notes.write_text(text)
        result = chain.EXP / 'result.md'
        text = result.read_text().replace('## 実行証拠\n', '## 実行証拠\n\n- ' + receipt['at_jst'] + ' ' + message + '\n', 1)
        text = re.sub(r'(## 次\n).*?(?=\n## |\Z)', r'\1\n' + next_action + '\n', text, count=1, flags=re.S)
        result.write_text(text)
        # Prepare after recording metrics so their push-validation fingerprint is current.
        for kind, candidate in candidates.items():
            metadata = chain.prepare(kind)
            assert metadata == before[kind]['metadata']
            package = chain.EXP / 'kaggle' / kind / metadata['code_file']
            candidate.update(package_sha256=file_sha(package), metadata_unchanged=True, prepared=True)
            repair.execution.command(['uv', 'run', 'python', 'scripts/validate_kaggle_metadata.py', '--package-dir', str(package.parent)])
            repair.execution.save(path, receipt)
        receipt['packages_prepared_at_jst'] = datetime.now(ZoneInfo('Asia/Tokyo')).isoformat()
        repair.execution.save(path, receipt)
        print(json.dumps({'evidence': str(path), 'tests_passed': 329, 'prepared': list(candidates)}, ensure_ascii=False))


if __name__ == '__main__':
    main()
