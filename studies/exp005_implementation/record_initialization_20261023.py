"""Record a read-only initialization diagnosis without restarting remote work."""
import hashlib
import json
import re
from datetime import datetime
from zoneinfo import ZoneInfo

from kaggle.api.kaggle_api_extended import KaggleApi
import run_corpus_parallel_20261023 as chain
import run_environment_repair as repair


def main():
    api = KaggleApi()
    api.authenticate()
    observation = json.loads((chain.ART / 'corpus_parallel_observation_20261023.json').read_text())
    state_bytes = chain.STATE.read_bytes()
    jobs = {}
    for kind, item in observation['jobs'].items():
        if not kind.startswith('data_worker_'):
            continue
        after = repair.remote_state(api, item['kernel'], item['version'])
        assert after['latest_version'] == item['version']
        path = chain.ART / f'kaggle_{kind}_v{item["version"]}_initialization_20261023.log'
        content = path.read_bytes()
        lines = content.decode().splitlines()
        markers = []
        for line in lines:
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict):
                markers.append(row)
        jobs[kind] = {
            'version': item['version'], 'remote_after_log_collection': after,
            'log_path': str(path), 'log_sha256': hashlib.sha256(content).hexdigest(),
            'log_bytes': len(content), 'initialization_markers': markers,
            'package_install_success_observed': any(line.startswith('Successfully installed') for line in lines),
            'task_results_observed': sum(row.get('stage') == 'task_result' for row in markers),
            'actual_processed_issues': None,
            'traceback_observed': any('Traceback (most recent call last)' in line for line in lines),
            'public_output_observation': item.get('inventory'),
            'log_collection_limit_seconds': 45,
            'local_log_reader_timeout_is_not_remote_timeout': True,
        }
    events = json.loads((chain.ART / 'kaggle_data_v5_events_20261023.json').read_text())
    split_time = next(e['time'] for e in events if '"split_counts"' in str(e.get('data', '')))
    installed = max(e['time'] for e in events if 'Successfully installed' in str(e.get('data', '')) and e['time'] < split_time)
    record = {
        'at_jst': datetime.now(ZoneInfo('Asia/Tokyo')).isoformat(),
        'jobs': jobs,
        'assessment': 'Initialization executed; task processing remains unconfirmed. No remote stop established.',
        'code_findings': {
            'setup_order': ['prepare_official_wheel_input', 'install_offline_wheels', 'external_input_view', 'verified_dependency_roots', 'attach_verified_repair_inputs', 'verify_input_manifest', 'verify_tokenizers', 'select_corpus_partition'],
            'all_dependency_roots_checked_before_partition_selection': True,
            'dependency_root_verification_has_no_incremental_progress_logging': True,
            'source': str(chain.EXP / 'dependency_inputs.py'),
            'setup_source': str(chain.EXP / 'exp005_external_rebench_edit_sft_data_worker_004.py'),
        },
        'previous_data_v5': {'source': str(chain.ART / 'kaggle_data_v5_events_20261023.json'),
                             'package_install_complete_seconds': installed,
                             'split_log_seconds': split_time,
                             'is_current_worker_progress': False},
        'controller': observation['process'],
        'recurring_automation': 'PAUSED', 'remote_mutation_performed': False,
        'retained_processed_issues': 908, 'retained_teacher_examples': 447,
        'retained_count_added_once': True,
    }
    path = chain.ART / 'teacher_initialization_assessment_20261023.json'
    repair.execution.save(path, record)
    repair.execution.record({'execution.corpus_parallel.initialization_observation': {
        'at_jst': record['at_jst'], 'evidence': str(path),
        'current_versions': {k: v['version'] for k, v in jobs.items()},
        'task_progress_confirmed': False, 'stall_confirmed': False,
        'worker005_repair_input_verification_observed': True,
    }})
    assert chain.STATE.read_bytes() == state_bytes, 'Parallel job state changed during diagnosis'
    reference = '[初期化ログの照合](artifacts/teacher_initialization_assessment_20261023.json)'
    message = '5本のパッケージ導入完了と005の修復入力検証ログを確認。課題処理件数は未確認。各workerは分割選択前に全依存入力を検証し、この部分の途中ログが不足している。停止は未確定、追加push・cancelなし。'
    next_action = '現在の5本を維持し、割当検証と新規課題結果の出現を確認する。定期監視PAUSED。' + reference + '。'
    readme = chain.EXP / 'README.md'
    readme.write_text(re.sub(r'^- 次:.*$', '- 次: ' + next_action, readme.read_text(), count=1, flags=re.M))
    notes = chain.EXP / 'SESSION_NOTES.md'
    text = notes.read_text()
    text = re.sub(r'(## 現在の作業\n).*?(?=\n## )', r'\1\n- ' + message + reference + '。\n', text, count=1, flags=re.S)
    text = re.sub(r'(## 次のアクション\n).*?(?=\n## |\Z)', r'\1\n' + next_action + '\n', text, count=1, flags=re.S)
    text = text.replace('## コマンドログ\n\n', '## コマンドログ\n\n- ' + record['at_jst'] + ' ' + message + ' 前回data v5は導入完了225.6秒から分割ログ8779.7秒まで初期化が続いた。過去の実測を現在の計算進捗とは扱わない。' + reference + '。\n\n', 1)
    notes.write_text(text)
    result = chain.EXP / 'result.md'
    text = result.read_text().replace('## 実行証拠\n', '## 実行証拠\n\n- ' + record['at_jst'] + ' ' + message + reference + '。\n', 1)
    text = re.sub(r'(## 次\n).*?(?=\n## |\Z)', r'\1\n' + next_action + '\n', text, count=1, flags=re.S)
    result.write_text(text)
    print(json.dumps({'evidence': str(path), 'at_jst': record['at_jst'], 'versions': {k: v['remote_after_log_collection'] for k, v in jobs.items()}}, ensure_ascii=False))


if __name__ == '__main__':
    main()
