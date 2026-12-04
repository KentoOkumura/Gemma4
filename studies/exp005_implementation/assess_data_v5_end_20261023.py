"""Reconcile data v5 checkpoint declarations, prior retention, logs and small proofs."""
import fcntl
import hashlib
import json
import tomllib
from collections import Counter
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from kaggle.api.kaggle_api_extended import KaggleApi
from run_environment_repair import fetch_json

EXP = Path('experiments/exp005_external_rebench_edit_sft')
ART = EXP / 'artifacts'
DEST = ART / 'data_v5_end_metadata_20261023'
OBS = ART / 'data_v5_end_observation_20261023.json'
KERNEL = 'kentookumura/exp005-external-rebench-edit-sft-data'


def read(path):
    return json.loads(path.read_text())


obs = read(OBS)
remote = obs['remote_after']
assert remote['latest_version'] == remote['version'] == 5
assert remote['version_status']['status'] == 'COMPLETE'
manifest = obs['metadata']['input_manifest.json']['value']
diagnostics = obs['metadata']['diagnostics.json']['value']
assert obs['metadata']['diagnostics.json']['sha256'] == manifest['files']['diagnostics.json']
old = read(ART / 'corpus_recovery_v2/artifacts/corpus_recovery/input_manifest.json')
assert old['files']['split_manifest.json'] == manifest['files']['split_manifest.json']
old_ids = set(old['retained_tasks'])
assert len(old_ids) == 574
inherited_names = {name: digest for name, digest in old['files'].items() if name.startswith('task_audits/')}
assert all(manifest['files'].get(name) == digest for name, digest in inherited_names.items())
sealed_ids = {name.split('/')[1] for name in manifest['files'] if name.endswith('/issue_checkpoint.json')}
assert len(sealed_ids) == manifest['processed_issues'] == 908
assert not manifest['execution_finished'] and manifest['expected_issues'] == 5219
events = read(ART / 'kaggle_data_v5_events_20261023.json')
rows = []
for e in events:
    for line in str(e.get('data', '')).splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict) and row.get('stage') == 'task_result':
            rows.append(row)
new_ids = {row['instance_id'] for row in rows}
assert len(new_ids) == len(rows) == 334
assert not new_ids & old_ids
assert new_ids | old_ids == sealed_ids
assert [r['completed'] for r in rows] == list(range(575, 909))
assert sum(r['teacher_examples'] for r in rows) == 180
assert sum(diagnostics['example_counts'].values()) == 267 + 180 == 447
assert sum(diagnostics['eligible_counts'].values()) == old['environment_verified'] + sum(r['environment_verified'] for r in rows)
api = KaggleApi()
api.authenticate()
selected = ['tox-dev__sphinx-autodoc-typehints-474', rows[-1]['instance_id']]
fetched = {}
for name in ['inherited_corpus.json'] + [
    f'task_audits/{issue}/issue_checkpoint.json' for issue in selected
] + [f'task_audits/tox-dev__sphinx-autodoc-typehints-474/{name}' for name in ('audit.json', 'examples.json')]:
    cached = DEST / 'artifacts/corpus' / name
    if cached.is_file() and hashlib.sha256(cached.read_bytes()).hexdigest() == manifest['files'][name]:
        value, digest = read(cached), manifest['files'][name]
    else:
        value, digest = fetch_json(api, KERNEL, 5, 'artifacts/corpus/' + name, DEST)
    assert digest == manifest['files'][name], name
    fetched[name] = value
receipt = fetched['inherited_corpus.json']
assert set(receipt['retained_tasks']) == old_ids
assert receipt['manifest_sha256'] == obs['markers'][next(i for i, r in enumerate(obs['markers']) if r.get('stage') == 'corpus_recovery_attached')]['manifest_sha256']
for issue in selected:
    prefix = 'task_audits/' + issue + '/'
    checkpoint = fetched[prefix + 'issue_checkpoint.json']
    assert all(manifest['files'][prefix + name] == digest for name, digest in checkpoint['files'].items())
sphinx = fetched['task_audits/tox-dev__sphinx-autodoc-typehints-474/audit.json']
sphinx_examples = fetched['task_audits/tox-dev__sphinx-autodoc-typehints-474/examples.json']
assert sphinx['environment_verified'] and sphinx['gold']['resolved'] and sphinx['teacher_tests']['resolved']
assert sphinx['empty']['fail_to_pass_all_failed'] and len(sphinx_examples) == 3
assert all(row['instance_id'] == sphinx['instance_id'] for row in sphinx_examples)
metrics = read(EXP / 'metrics.json')['evidence']['execution']
controller = read(ART / 'corpus_to_data_v5_continuation.json')
local = {'pids': {}, 'locks': {}, 'heartbeat': read(ART / 'execution_heartbeat.json')}
for pid in {metrics['runner']['process_id'], controller['process_id']}:
    path = Path('/proc') / str(pid)
    local['pids'][str(pid)] = {'exists': path.exists()}
    if path.exists():
        local['pids'][str(pid)]['cmdline'] = (path / 'cmdline').read_bytes().replace(b'\0', b' ').decode()
        local['pids'][str(pid)]['children'] = (path / 'task' / str(pid) / 'children').read_text()
for name in ('execution.lock', 'corpus_to_data_v5_continuation.lock'):
    with (ART / name).open('a+') as stream:
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            local['locks'][name] = True
        else:
            local['locks'][name] = False
            fcntl.flock(stream, fcntl.LOCK_UN)
assert not any(row['exists'] for row in local['pids'].values())
assert not any(local['locks'].values())
automation = tomllib.loads(Path('/mnt/c/Users/kento/.codex/automations/gemma4-exp005/automation.toml').read_text())
assert automation['status'] == 'PAUSED'
teacher = read(ART / 'teacher_preparation_state.json')
assert all(j['phase'] == 'verified' for j in teacher['jobs'].values()) and len(teacher['jobs']) == 31
partial_event = next(e for e in events if 'Save partial corpus and resume' in str(e.get('data', '')))
report = {
    'at_jst': datetime.now(ZoneInfo('Asia/Tokyo')).isoformat(), 'kernel': KERNEL, 'version': 5,
    'remote_status': 'COMPLETE', 'outcome': 'partial_corpus_saved', 'execution_finished': False,
    'processed_issues': 908, 'expected_issues': 5219, 'remaining_issues': 4311,
    'inherited_issues': 574, 'newly_processed_issues': 334,
    'teacher_examples': 447, 'inherited_teacher_examples': 267, 'new_teacher_examples': 180,
    'example_counts': diagnostics['example_counts'], 'eligible_counts': diagnostics['eligible_counts'],
    'environment_verified': sum(diagnostics['eligible_counts'].values()),
    'new_environment_verified': sum(r['environment_verified'] for r in rows),
    'new_teacher_issues': sum(r['teacher_examples'] > 0 for r in rows),
    'manifest_sha256': obs['metadata']['input_manifest.json']['sha256'],
    'diagnostics_sha256': obs['metadata']['diagnostics.json']['sha256'],
    'split_manifest_sha256': manifest['files']['split_manifest.json'],
    'manifest_declared_files': len(manifest['files']),
    'retained_file_declarations_matched': len(inherited_names),
    'new_and_retained_checkpoint_sets_disjoint_and_complete': True,
    'small_metadata_and_selected_checkpoint_hashes_verified': True,
    'all_v5_output_files_reverified_after_publication': False,
    'split_body_not_downloaded': 'Exceeded 2 MB evidence limit; SHA unchanged from verified preservation input.',
    'sphinx': {'instance_id': sphinx['instance_id'], 'environment_verified': True,
               'empty_required_tests_failed': True, 'gold_resolved': True, 'teacher_resolved': True,
               'teacher_examples': len(sphinx_examples), 'gold_test_counts': dict(Counter(sphinx['gold']['tests'].values())),
               'teacher_test_counts': dict(Counter(sphinx['teacher_tests']['tests'].values()))},
    'partial_save_log_time_seconds': partial_event.get('time'),
    'last_log_time_seconds': events[-1].get('time'),
    'local_processes': local, 'recurring_monitor': 'PAUSED', 'prior_31_groups_unchanged': True,
    'log': obs['log'], 'observation': str(OBS), 'additional_push_performed': False,
    'training_started': False,
}
target = ART / 'data_v5_end_assessment_20261023.json'
target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
print(json.dumps(report, ensure_ascii=False, indent=2))
