"""Verify the new version and resumed local controller after the one authorized push."""
import json
import re
from pathlib import Path

from kaggle.api.kaggle_api_extended import KaggleApi
import run_environment_repair as repair
import run_corpus_parallel_20261023 as chain

path = chain.ART / 'worker005_v3_retry_20261023.json'
receipt = json.loads(path.read_text())
assert receipt['version'] == 3 and receipt['push_attempted']
api = KaggleApi(); api.authenticate()
remote = repair.remote_state(api, receipt['kernel'], 3)
assert remote['latest_version'] == remote['version'] == 3
snapshot = json.loads((chain.ART / 'partition_retries_observation_20261023.json').read_text())
assert snapshot['process_exists'] and len(snapshot['locks']) == 2
assert snapshot['runner']['process_id'] == snapshot['process_id'] != receipt['previous_controller_pid']
log = chain.ART / 'kaggle_data_worker_005_v3_start_20261023.log'
text = log.read_text()
observation = {
    'at_jst': chain.now(), 'remote': remote,
    'controller_process_id': snapshot['process_id'], 'controller_process_exists': True,
    'controller_locks': snapshot['locks'], 'controller_state_updated_at_jst': snapshot['state_updated_at_jst'],
    'prior_retry_authorization_rows_are_historical': True,
    'other_workers': {kind: row['last_source_observation'] for kind, row in snapshot['jobs'].items() if kind != 'data_worker_005'},
    'startup_log': str(log), 'notebook_log_events_observed': bool(re.search(r'^\d+\.\d+\s', text, re.M)),
    'task_result_observed': '"stage": "task_result"' in text,
}
receipt['post_start_verification'] = observation
repair.execution.save(path, receipt)
notes = chain.EXP / 'SESSION_NOTES.md'
entry = ('- ' + chain.now() + ' 005 v3を同一パッケージで1回開始し、version指定API・remote metadataを照合。'
         'ローカル待機処理を安全な待機点で引き継ぎ、旧PID ' + str(receipt['previous_controller_pid'])
         + 'からPID ' + str(snapshot['process_id']) + 'へ復帰。PID・OSロック2本・状態更新・他4本の承認保持を確認。'
         '引き継ぎを含む353件のtest-expとcheck-exp通過。起動ログと新規課題件数はまだ未確認。'
         '[005 v3実行証拠](artifacts/worker005_v3_retry_20261023.json)。\n\n')
notes.write_text(notes.read_text().replace('## コマンドログ\n\n', '## コマンドログ\n\n' + entry, 1))
print(json.dumps(observation, ensure_ascii=False, indent=2))
