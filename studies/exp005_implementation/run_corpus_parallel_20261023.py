"""One authorized preservation, then five disjoint corpus workers; never retry a push."""

import argparse
import json
import os
import re
import subprocess
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from kaggle.api.kaggle_api_extended import KaggleApi
import run_environment_repair as repair

EXP, ART = repair.EXP, repair.execution.ARTIFACTS
STATE = ART / 'corpus_parallel_run_20261023.json'
LOCK = ART / 'corpus_parallel_run_20261023.lock'
LOG = ART / 'corpus_parallel_run_20261023.log'


def now():
    return datetime.now(ZoneInfo('Asia/Tokyo')).isoformat()


def save(state, **updates):
    state.update(at_jst=now(), **updates)
    repair.execution.save(STATE, state)


def documents(message, next_action):
    evidence = '[並列再開の実行証拠](artifacts/corpus_parallel_run_20261023.json)'
    path = EXP / 'README.md'
    text = re.sub(r'^- 次:.*$', '- 次: ' + message + ' ' + evidence + '。', path.read_text(), count=1, flags=re.M)
    path.write_text(text)
    path = EXP / 'SESSION_NOTES.md'
    text = re.sub(r'(## 現在の作業\n).*?(?=\n## )', r'\1\n- ' + message + ' ' + evidence + '。\n', path.read_text(), count=1, flags=re.S)
    text = re.sub(r'(## 次のアクション\n).*?(?=\n## |\Z)', r'\1\n' + next_action + ' ' + evidence + '。\n', text, count=1, flags=re.S)
    text = text.replace('## コマンドログ\n\n', '## コマンドログ\n\n- ' + now() + ' ' + message + ' ' + evidence + '。\n\n', 1)
    path.write_text(text)
    path = EXP / 'result.md'
    text = re.sub(r'(## 次\n).*?(?=\n## |\Z)', r'\1\n' + next_action + ' ' + evidence + '。定期監視はPAUSED。\n', path.read_text(), count=1, flags=re.S)
    text = text.replace('## 実行証拠\n', '## 実行証拠\n\n- ' + now() + ' ' + message + ' ' + evidence + '。\n', 1)
    path.write_text(text)


def prepare(kind):
    kernel_id = repair.execution.config()['runtime']['kaggle'][kind]['kernel_id']
    repair.execution.make('prepare-kaggle-notebooks', f'EXTRA_ARGS=--notebook {kind} --no-src --run-on-push --kernel-id {kernel_id}')
    package = EXP / 'kaggle' / kind
    metadata = json.loads((package / 'kernel-metadata.json').read_text())
    assert metadata['is_private'] and not any(metadata[k] for k in ('enable_gpu', 'enable_tpu', 'enable_internet'))
    assert not metadata.get('machine_shape')
    code = package / metadata['code_file']
    assert code.stat().st_size < 900_000, 'Notebook payload too large; do not push'
    return metadata


def launch(api, state, kind):
    assert kind not in state['jobs'], 'Push already attempted; inspect without repeating'
    metadata = prepare(kind)
    expected = repair.execution.config()['runtime']['kaggle'][kind]
    assert metadata['id'] == expected['kernel_id']
    assert metadata['kernel_sources'] == expected['kernel_sources']
    repair.ensure_new_kernel(api, metadata)
    state['jobs'][kind] = {'phase': 'dispatching', 'at_jst': now(), 'metadata': metadata, 'kernel': metadata['id']}
    save(state)
    result = repair.execution.make('push-kaggle-notebook', 'NOTEBOOK=' + kind)
    match = re.search(r'Kernel version (\d+) successfully pushed', result.stdout)
    assert match, 'Push response uncertain; do not retry'
    version = int(match[1])
    assert version == 1, 'Unexpected existing notebook version'
    state['jobs'][kind].update(phase='running', version=version, pushed_at_jst=now())
    save(state)
    repair.execution.event('notebook_started', kind=kind, kernel=metadata['id'], version=version, metadata=metadata)
    repair.execution.verify_remote_metadata(kind, metadata, version)
    observation = repair.remote_state(api, metadata['id'], version)
    assert observation['latest_version'] == version
    state['jobs'][kind].update(observation=observation, metadata_verified=True)
    save(state)
    print(json.dumps({'stage': 'parallel_job_started', 'kind': kind, 'version': version, 'at_jst': now()}), flush=True)


def verify_saved(api, state, entry):
    from data_pipeline import digest, file_sha
    kind = entry['preservation_kind']
    job = state['jobs'][kind]
    destination = ART / 'corpus_parallel_saved_v1_20261023'
    proof, proof_sha = repair.fetch_json(api, job['kernel'], 1, 'artifacts/corpus_saved/verification.json', destination)
    partitions, partition_sha = repair.fetch_json(api, job['kernel'], 1, 'artifacts/corpus_saved/partitions.json', destination)
    manifest, manifest_sha = repair.fetch_json(api, job['kernel'], 1, 'artifacts/corpus_saved/input_manifest.json', destination)
    plan = entry['plan']
    assert manifest_sha == plan['source_manifest_sha256'] == proof['manifest_sha256']
    assert proof['all_files_verified'] and proof['verified_files'] == len(manifest['files']) == 10518
    assert proof['processed_issues'] == plan['processed_issues'] == 908
    assert proof['teacher_examples'] == plan['teacher_examples'] == 447
    assert proof['environment_verified'] == 111
    assert proof['remaining_issues'] == partitions['remaining_issues'] == 4311
    assert proof['worker_task_counts'] == [863, 862, 862, 862, 862]
    assert proof['plan_sha256'] == partitions['plan_sha256'] == entry['plan_sha256'] == digest(plan)
    assert proof['partitions_sha256'] == partition_sha
    assert partitions['source_manifest_sha256'] == manifest_sha
    assert partitions['expected_issues'] == 5219
    retained = partitions['retained_tasks']
    assert len(retained) == len(set(retained)) == 908
    assert digest(retained) == partitions['retained_task_ids_sha256']
    sealed = {Path(n).parts[1] for n in manifest['files'] if n.startswith('task_audits/') and n.endswith('/issue_checkpoint.json')}
    assert set(retained) == sealed
    groups = partitions['groups']
    assert len(groups) == 5 and [len(g['task_ids']) for g in groups] == proof['worker_task_counts']
    remaining = []
    for index, group in enumerate(groups):
        assert group['index'] == index and digest(group['task_ids']) == group['task_ids_sha256']
        remaining.extend(group['task_ids'])
    assert len(remaining) == len(set(remaining)) == 4311
    assert not set(remaining) & set(retained)
    assert digest(retained + remaining) == partitions['task_order_sha256']
    original = ART / 'data_v5_end_metadata_20261023/artifacts/corpus/input_manifest.json'
    assert file_sha(original) == manifest_sha
    after = repair.remote_state(api, job['kernel'], 1)
    assert after['latest_version'] == 1 and after['status']['status'] == 'COMPLETE'
    config = repair.execution.config()
    config['external_data']['corpus_parallel'].update(verification_sha256=proof_sha, partitions_sha256=partition_sha)
    repair.execution.write_config(config)
    job.update(phase='verified', proof=proof, verification_sha256=proof_sha, partitions_sha256=partition_sha, observation=after)
    save(state, phase='starting_five_workers', retained_processed_issues=908, retained_teacher_examples=447,
         remaining_issues=4311, partition_counts=proof['worker_task_counts'])
    repair.execution.record({'execution.corpus_parallel': {'state': str(STATE), 'phase': state['phase'],
        'retained_processed_issues': 908, 'retained_teacher_examples': 447, 'remaining_issues': 4311,
        'verification_sha256': proof_sha, 'manifest_sha256': manifest_sha,
        'partitions_sha256': partition_sha, 'retained_count_added_once': True}}, status='running')
    print(json.dumps({'stage': 'saved_corpus_verified', **proof}), flush=True)


def execute(resume_unsubmitted=False):
    from corpus_parallel import parallel_config_digest
    from data_pipeline import file_sha
    with repair.execution.execution_lock(LOCK), repair.execution.execution_lock(ART / 'execution.lock'):
        previous = json.loads(STATE.read_text()) if STATE.exists() else None
        if previous:
            assert resume_unsubmitted and previous['phase'] == 'blocked' and not previous['jobs'], 'A push was already attempted; inspect without retry'
        config = repair.execution.config()
        entry = config['external_data']['corpus_parallel']
        assert parallel_config_digest(config) == entry['consumer_config_sha256']
        assert file_sha(EXP / (EXP.name + '_data.py')) == entry['plan']['current_contract']['source']
        test = ART / 'corpus_parallel_tests_20261023.log'
        match = re.search(r'^(\d+) passed in', test.read_text(), re.M)
        assert match and int(match[1]) >= 319 and 'FAILED' not in test.read_text()
        assert 'All checks passed!' in (ART / 'corpus_parallel_check_20261023.log').read_text()
        assert 'experiment validation passed (strict)' in (ART / 'corpus_parallel_validate_20261023.log').read_text()
        teacher = ART / 'teacher_preparation_state.json'
        before_teacher = file_sha(teacher)
        state = {'authorization': entry['plan']['authorization'], 'plan_sha256': entry['plan_sha256'],
                 'started_at_jst': now(), 'process_id': os.getpid(), 'phase': 'preflight', 'jobs': {},
                 'previous_teacher_sha256': before_teacher, 'recurring_automation': 'PAUSED',
                 'lock': str(LOCK), 'tests_passed': int(match[1]), 'automatic_retry_pushes': 0}
        if previous:
            state['unsubmitted_preflight_history'] = previous
        save(state)
        try:
            api = KaggleApi(); api.authenticate()
            remote = repair.remote_state(api, entry['plan']['source_kernel'], 5)
            assert remote['latest_version'] == 5 and remote['status']['status'] == 'COMPLETE'
            state['source_preflight'] = remote
            save(state)
            repair.execution.record({'execution.runner': {'process_id': os.getpid(), 'state': 'corpus_parallel_dispatch',
                'entrypoint': Path(__file__).name, 'lock': str(LOCK), 'heartbeat': str(STATE)},
                'execution.corpus_parallel': {'state': str(STATE), 'phase': 'preserving_data_v5'},
                'execution.stop_reason': None}, status='running')
            kind = entry['preservation_kind']
            launch(api, state, kind)
            save(state, phase='waiting_for_preservation')
            documents('保存済みdata v5の全ファイルと課題契約をKaggleで再検証中。検証成功後に未処理課題だけを5本で並行再開する。定期監視はPAUSED',
                      '保存検証の公開manifestと件数を照合し、検証済み分割の5本を各1回開始する。既存の教師条件・評価分割は維持する')
            deadline = time.monotonic() + config['runtime']['notebook_time_limit_hours'] * 3600
            failures = 0
            while time.monotonic() < deadline:
                try:
                    remote = repair.remote_state(api, state['jobs'][kind]['kernel'], 1)
                except Exception as error:
                    failures += 1
                    save(state, consecutive_api_errors=failures, last_api_error=type(error).__name__)
                    if failures >= 5:
                        raise RuntimeError('Status API unavailable; computation is unconfirmed, no repeat push') from None
                    time.sleep(45); continue
                failures = 0
                assert remote['latest_version'] == 1
                state['jobs'][kind]['observation'] = remote
                save(state, consecutive_api_errors=0)
                status = remote['status']['status']
                if status == 'COMPLETE':
                    verify_saved(api, state, entry)
                    break
                if status not in {'RUNNING', 'QUEUED', 'PENDING'}:
                    raise RuntimeError('Preservation v1 ended with ' + status + '; inspect without retry')
                time.sleep(45)
            else:
                raise RuntimeError('Observation window ended; notebook was not cancelled')
            for kind in entry['workers']:
                launch(api, state, kind)
            assert file_sha(teacher) == before_teacher, 'Historical teacher state was unexpectedly changed'
            save(state, phase='five_workers_started_controller_finished', controller_finished_at_jst=now())
            repair.execution.record({'execution.corpus_parallel': {'state': str(STATE), 'phase': state['phase'],
                'retained_processed_issues': 908, 'retained_teacher_examples': 447, 'remaining_issues': 4311,
                'partition_counts': state['partition_counts'], 'workers': entry['workers'],
                'retained_count_added_once': True}, 'execution.runner.state': 'finished'}, status='running')
            documents('data v5の全保存ファイル・課題契約・教師集計を再検証し、未処理課題を重複なく分割した5本を各v1で開始。起動用の単発処理は終了、定期監視はPAUSED',
                      '5本のversion別起動ログと新規課題件数を確認する。出力は各担当分だけを集計し、保存済み基準分を全体へ一度だけ加える。期限時の途中保存は全件終了と区別する')
        except Exception as error:
            save(state, phase='blocked', error_type=type(error).__name__, error=str(error)[:1200])
            repair.execution.record({'execution.corpus_parallel': {'state': str(STATE), 'phase': 'blocked'},
                'execution.runner.state': 'stopped', 'execution.stop_reason': str(error)[:1200]}, status='failed')
            documents('並列再開の単発処理が保留。既に開始したNotebookと元出力を保持し、追加pushはしていない。定期監視はPAUSED',
                      '並列再開stateの対象version・理由と公開出力を確認し、同じ対象を繰り返しpushしない')
            raise


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--detach', action='store_true')
    parser.add_argument('--resume-unsubmitted', action='store_true')
    args = parser.parse_args()
    if args.detach:
        if STATE.exists():
            previous = json.loads(STATE.read_text())
            assert args.resume_unsubmitted and previous['phase'] == 'blocked' and not previous['jobs'], 'Already attempted a push'
        with LOG.open('a') as stream:
            child = subprocess.Popen(['uv', 'run', 'python', str(Path(__file__).resolve())] + (['--resume-unsubmitted'] if args.resume_unsubmitted else []), cwd=repair.execution.ROOT,
                env=repair.execution.ENV, stdin=subprocess.DEVNULL, stdout=stream, stderr=subprocess.STDOUT, start_new_session=True)
        print(json.dumps({'launcher_pid': child.pid, 'state': str(STATE), 'log': str(LOG)}))
    else:
        execute(args.resume_unsubmitted)
