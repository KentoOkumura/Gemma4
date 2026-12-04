"""Record a repeated pre-code mount failure after the only authorized v3 push."""
import json

from inspect_output_inventory import inspect
import run_corpus_parallel_20261023 as chain
import run_environment_repair as repair

path = chain.ART / 'worker005_v3_retry_20261023.json'
receipt = json.loads(path.read_text())
assert receipt['version'] == 3 and receipt['push_attempted']
row = inspect({'kind': 'data_worker_005', 'kernel': receipt['kernel'], 'version': 3})
assert row['matches_latest_version'] and row['version_status']['status'] == 'ERROR'
reason = row['version_status']['failureMessage']
assert 'ERRORED_MOUNTING_DATASET' in reason and 'gemma-4-31b-it-qat-q4_0-unquantized/2' in reason
assert not row['output_inventory']['files'] and not row['output_inventory']['has_more']
receipt.update(phase='failed_before_notebook_code', failure_observed_at_jst=chain.now(),
               latest_observation=row, failure_category='kaggle_input_mount_before_notebook_execution',
               new_teacher_tasks_processed=0, new_teacher_examples=0, further_retry_authorized=False,
               next_action='Investigate the repeated model input mount failure before proposing another push.')
repair.execution.save(path, receipt)
repair.execution.record({
    'execution.jobs.data_worker_005.3.outcome': 'failed',
    'execution.jobs.data_worker_005.3.failure_category': receipt['failure_category'],
    'execution.jobs.data_worker_005.3.failure_message': reason,
    'execution.jobs.data_worker_005.3.failure_evidence': str(path),
    'execution.jobs.data_worker_005.3.latest_observation': row,
    'execution.corpus_parallel.worker005_failure_evidence': str(path),
    'execution.corpus_parallel.worker005_additional_retry_authorized': False,
}, status='running')
message = ('承認済み005 v3を1回送信したが、同じKaggleモデル入力接続エラーでコード開始前に失敗。'
           '追加pushは保留。他4本の継続処理はPID7269・OSロック保持で復帰。定期監視PAUSED')
chain.documents(message, '[005 v3の失敗証拠](artifacts/worker005_v3_retry_20261023.json)を参照し、'
                '同じモデル入力接続失敗への対処を確認するまで再送しない。他4本の既承認の継続を維持する')
notes = chain.EXP / 'SESSION_NOTES.md'
text = notes.read_text().replace('起動ログと新規課題件数はまだ未確認。',
    '直後の12:28 JSTのversion指定APIで同じモデル入力接続エラーを確認。コード開始前に失敗し新規課題・教師例は0件。', 1)
notes.write_text(text)
print(json.dumps({'at_jst': receipt['failure_observed_at_jst'], 'version': 3,
                  'phase': receipt['phase'], 'public_output_files': len(row['output_inventory']['files']),
                  'further_retry_authorized': False, 'evidence': str(path)}, ensure_ascii=False))
