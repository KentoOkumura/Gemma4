"""Record verified preservation and the single data v5 dispatch without retrying."""

import fcntl
import json
import re
import tomllib
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import run_environment_repair as repair
from inspect_output_inventory import inspect
from run_corpus_recovery_20261022 import ART, EXP, STATE, sha


def process(pid):
    path = Path('/proc') / str(pid)
    if not path.exists():
        return {'pid': pid, 'exists': False, 'children': []}
    return {
        'pid': pid,
        'exists': True,
        'cmdline': (path / 'cmdline').read_bytes().replace(b'\0', b' ').decode(),
        'children': (path / 'task' / str(pid) / 'children').read_text().split(),
    }


def lock_held(path):
    with path.open('a+') as stream:
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
        else:
            fcntl.flock(stream, fcntl.LOCK_UN)
            return False


state = json.loads(STATE.read_text())
job = state['jobs']['corpus_recover']
observation_path = ART / 'data_v5_start_observation_20261022.json'
observation = json.loads(observation_path.read_text())
teacher = json.loads((ART / 'teacher_preparation_state.json').read_text())
controller = json.loads((ART / 'corpus_to_data_v5_continuation.json').read_text())
metrics = json.loads((EXP / 'metrics.json').read_text())['evidence']['execution']
assert job['phase'] == 'verified' and job['version'] == 2
assert observation['preservation']['status']['status'] == 'COMPLETE'
assert observation['proof']['all_files_verified']
assert job['manifest_sha256'] == observation['proof']['manifest_sha256']
assert job['verification_sha256'] == observation['proof_sha256']
assert controller['phase'] == 'data_v5_started_controller_finished'
assert controller['resume_calls'] == 1 and controller['additional_preservation_pushes'] == 0
assert teacher['data']['version'] == 5 and teacher['data']['phase'] == 'running'
assert metrics['runner']['state'] == 'teacher_started_controller_finished'
assert all(item['phase'] == 'verified' for item in teacher['jobs'].values())
assert len(teacher['jobs']) == 31
metadata = teacher['data']['metadata']
assert metadata['is_private'] and not any(metadata[k] for k in ('enable_gpu', 'enable_tpu', 'enable_internet'))
assert job['kernel'] in metadata['kernel_sources']
automation = tomllib.loads(Path('/mnt/c/Users/kento/.codex/automations/gemma4-exp005/automation.toml').read_text())
assert automation['status'] == 'PAUSED'
remote = inspect({'kind': 'data', 'kernel': metadata['id'], 'version': 5})
assert remote['matches_latest_version']
assert remote['version_status']['status'] == 'RUNNING', remote['version_status']
local = {
    'runner': process(metrics['runner']['process_id']),
    'continuation': process(controller['process_id']),
    'locks': {name: lock_held(ART / name) for name in ('execution.lock', 'corpus_to_data_v5_continuation.lock')},
    'exit_interpretation': 'Finite launchers finished normally after the authorized data v5 dispatch.',
}
assert not local['runner']['exists'] and not local['continuation']['exists']
assert not any(local['locks'].values())
at = datetime.now(ZoneInfo('Asia/Tokyo')).isoformat()
target = ART / 'corpus_v2_complete_data_v5_started_20261022.json'
report = {
    'observed_at_jst': at,
    'preservation_version': 2,
    'preservation_status': 'COMPLETE',
    'proof': observation['proof'],
    'verification_sha256': observation['proof_sha256'],
    'data_started_at_jst': datetime.fromisoformat(metrics['jobs']['data']['5']['at']).astimezone(ZoneInfo('Asia/Tokyo')).isoformat(),
    'data_remote': remote,
    'data_push_count_after_v4': 1,
    'log_observation': str(observation_path),
    'log_observation_sha256': sha(observation_path),
    'new_task_progress_confirmed': False,
    'data_v5_retained_input_revalidation_confirmed': False,
    'local_processes': local,
    'recurring_automation': 'PAUSED',
    'training_started': False,
    'interpretation': 'Preservation verified; data v5 dispatched. Empty live log / ReadTimeout is not evidence of computation stopping or advancing.',
}
repair.execution.save(target, report)
with repair.execution.execution_lock(ART / 'execution.lock'):
    repair.execution.record({
        'execution.jobs.corpus_recover.2.outcome': 'complete',
        'execution.jobs.corpus_recover.2.verification': {
            **observation['proof'], 'verification_sha256': observation['proof_sha256'], 'evidence': str(STATE),
        },
        'execution.jobs.data.5.start_observation': str(target),
        'execution.corpus_v2_completion_observation': str(target),
    })
    reference = '[保存検証とv5開始確認](artifacts/corpus_v2_complete_data_v5_started_20261022.json)'
    current = '保存用v2は全ファイル検証済み。保持した課題・教師例を入力に接続し、data v5を1回開始済み。v5内での再検証と新規課題処理のログはまだ未確認。単発の起動処理は正常終了し、定期監視はPAUSED。' + reference + '。'
    next_action = 'data v5の入力再検証・Sphinx再処理・新しい教師生成をversion別ログで確認する。' + reference + '。学習と比較は未実施。'
    path = EXP / 'README.md'
    path.write_text(re.sub(r'^- 次:.*$', '- 次: ' + current, path.read_text(), count=1, flags=re.M))
    path = EXP / 'SESSION_NOTES.md'
    text = re.sub(r'(## 現在の作業\n).*?(?=\n## )', r'\1\n- ' + current + '\n', path.read_text(), count=1, flags=re.S)
    text = re.sub(r'(## 次のアクション\n).*?(?=\n## |\Z)', r'\1\n' + next_action + '\n', text, count=1, flags=re.S)
    entry = '- ' + at + ' 完了連絡後、保存用v2の公開verificationとmanifest SHAを再照合。全6,633ファイル、575課題中574課題を保持し、Sphinxの旧失敗1件を再処理用に履歴へ分けた。保持教師は267例。承認済みdata v5は10:50 JSTに1回開始済み。v5指定APIはRUNNING、live logはReadTimeoutでイベント0件のため新規進捗を未確認と記録。起動PIDと継続PIDは不在、両OSロックは解放済みで、単発処理の正常終了に一致。追加push・定期監視再開なし。' + reference + '。\n\n'
    path.write_text(text.replace('## コマンドログ\n\n', '## コマンドログ\n\n' + entry, 1))
    path = EXP / 'result.md'
    text = re.sub(r'(## 次\n).*?(?=\n## |\Z)', r'\1\n' + next_action + ' 定期監視はPAUSED。\n', path.read_text(), count=1, flags=re.S)
    text = text.replace('## 実行証拠\n', '## 実行証拠\n\n- ' + at + ' 保存用v2の全ファイル検証とdata v5開始を再照合した。保存済み教師とv5の新規生成は区別し、新規課題進捗は未確認。' + reference + '。\n', 1)
    path.write_text(text)
print(json.dumps(report, ensure_ascii=False, indent=2))
