"""Launch one preservation job; verify it before authorizing one data v5 push."""
import argparse
import hashlib
import json
import os
import re
import subprocess
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from kaggle.api.kaggle_api_extended import KaggleApi
import run_environment_repair as repair

EXP, ART = repair.EXP, repair.execution.ARTIFACTS
KIND = 'corpus_recover'
STATE = ART / 'corpus_recovery_run_20261022.json'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(action):
    launch_data = False
    with repair.execution.execution_lock(ART / 'execution.lock'):
        value = repair.execution.config()
        entry = value['external_data']['corpus_recovery']
        teacher_path = ART / 'teacher_preparation_state.json'
        teacher = json.loads(teacher_path.read_text())
        api = KaggleApi(); api.authenticate()
        state = json.loads(STATE.read_text()) if STATE.exists() else {'authorization': entry['plan']['authorization'], 'plan_sha256': entry['plan_sha256'], 'jobs': {}}
        assert state['plan_sha256'] == entry['plan_sha256']
        if action == 'launch':
            assert not state['jobs'], 'No automatic additional push'
            assert teacher['data']['phase'] == 'blocked' and teacher['data']['version'] == 4
            assert len(teacher['jobs']) == 31 and all(j['phase'] == 'verified' for j in teacher['jobs'].values())
            test = ART / 'corpus_recovery_tests_20261022.log'
            match = re.search(r'^(\d+) passed in', test.read_text(), re.MULTILINE)
            assert match and int(match[1]) >= 278 and 'FAILED' not in test.read_text()
            check = ART / 'corpus_recovery_check_20261022.log'
            validation = ART / 'corpus_recovery_validate_20261022.log'
            assert 'All checks passed!' in check.read_text() and 'error' not in check.read_text().lower()
            assert 'experiment validation passed (strict)' in validation.read_text()
            remote = repair.remote_state(api, entry['plan']['source_kernel'], 4)
            assert remote['latest_version'] == 4 and remote['status']['status'] == 'CANCEL_ACKNOWLEDGED'
            assert 'max allowed execution duration' in remote['status']['failureMessage']
            repair.execution.make('prepare-kaggle-notebooks', f'EXTRA_ARGS=--notebook {KIND} --no-src --run-on-push --kernel-id {entry["kernel"]}')
            metadata = json.loads((EXP / 'kaggle' / KIND / 'kernel-metadata.json').read_text())
            assert metadata['is_private'] and not any(metadata[k] for k in ('enable_gpu', 'enable_tpu', 'enable_internet'))
            assert metadata['kernel_sources'] == [entry['plan']['source_kernel']]
            assert not metadata['model_sources'] and not metadata['dataset_sources']
            repair.ensure_new_kernel(api, metadata)
            state.update(source_preflight=remote, validation={'tests': int(match[1]), 'logs_sha256': {str(p): sha(p) for p in (test,check,validation)}},
                         previous_teacher_sha256=sha(teacher_path), source_sha256={n:sha(EXP/n) for n in ('corpus_recovery.py', 'data_deadline.py', 'data_pipeline.py', 'environment.py', 'environment_repair.py', EXP.name+'_data.py', EXP.name+'_corpus_recover.py')})
            state['jobs'][KIND] = {'phase': 'dispatching', 'metadata': metadata}
            repair.execution.save(STATE, state)
            notes = EXP / 'SESSION_NOTES.md'
            notes.write_text(notes.read_text().replace('## コマンドログ\n\n', '## コマンドログ\n\n- '+datetime.now(ZoneInfo('Asia/Tokyo')).isoformat()+' 保存用初回push前確認: private・CPU・GPU/TPU無効・internet無効・固定Docker。data v4の元出力のみを接続し、575課題の内容検証・保存後に1回だけdata v5を許可する。定期監視はPAUSED。\n\n',1))
            result = repair.execution.make('push-kaggle-notebook', 'NOTEBOOK='+KIND)
            pushed = re.search(r'Kernel version (\d+) successfully pushed', result.stdout)
            assert pushed, 'Push result uncertain; inspect without retry'
            version = int(pushed[1]); assert version == 1
            state['jobs'][KIND].update(phase='running', version=version, kernel=metadata['id'], at_jst=datetime.now(ZoneInfo('Asia/Tokyo')).isoformat())
            repair.execution.save(STATE, state)
            repair.execution.event('notebook_started', kind=KIND, kernel=metadata['id'], version=version, metadata=metadata)
            repair.execution.verify_remote_metadata(KIND, metadata, version)
            repair.execution.record({'execution.corpus_recovery_20261022': {'evidence': str(STATE), 'phase': 'verifying_partial_output', 'version': version}, 'execution.stop_reason': None}, status='running')
            assert sha(teacher_path) == state['previous_teacher_sha256']
            print(json.dumps(state['jobs'][KIND], ensure_ascii=False)); return
        job = state['jobs'][KIND]
        remote = repair.remote_state(api, job['kernel'], job['version'])
        state['latest_remote'] = remote
        repair.execution.save(STATE, state)
        print(json.dumps(remote, ensure_ascii=False), flush=True)
        if action == 'inspect' or remote['status']['status'] != 'COMPLETE':
            return
        assert job['version'] == remote['latest_version']
        assert job['version'] in {1, 2}
        assert not state.get('data_retry_authorized'), 'Data v5 already authorized; inspect instead'
        proof, proof_sha = repair.fetch_json(api, job['kernel'], job['version'], 'artifacts/corpus_recovery/verification.json', ART / f'corpus_recovery_v{job["version"]}')
        manifest, manifest_sha = repair.fetch_json(api, job['kernel'], job['version'], 'artifacts/corpus_recovery/input_manifest.json', ART / f'corpus_recovery_v{job["version"]}')
        assert manifest_sha == proof['manifest_sha256'] and proof['all_files_verified']
        assert proof['plan_sha256'] == manifest['plan_sha256'] == entry['plan_sha256']
        assert manifest['source_contract'] == entry['source_contract']
        assert proof['verified_files'] == len(manifest['files'])
        assert proof['verified_issues'] == 575 and proof['retained_issues'] == 574 and proof['archived_issues'] == 1
        assert proof['teacher_examples'] == 267 and proof['environment_verified'] == 69
        ids = [r['instance_id'] for r in entry['plan']['observed_results']]
        assert manifest['retained_tasks'] == [i for i in ids if i not in entry['plan']['rerun_reasons']]
        assert manifest['archived_tasks'] == list(entry['plan']['rerun_reasons'])
        assert all(sha(EXP / name) == expected for name,expected in state['source_sha256'].items())
        assert sha(teacher_path) == state['previous_teacher_sha256']
        old = repair.remote_state(api, entry['plan']['source_kernel'], 4)
        assert old['latest_version'] == 4 and old['status']['status'] == 'CANCEL_ACKNOWLEDGED'
        entry['manifest_sha256'] = manifest_sha
        from corpus_recovery import corpus_config_digest
        assert corpus_config_digest(value) == entry['consumer_config_sha256']
        assert sha(EXP / (EXP.name+'_data.py')) == entry['consumer_source_sha256']
        sources = value['runtime']['kaggle']['data']['kernel_sources']
        if job['kernel'] not in sources:
            sources.append(job['kernel'])
        repair.execution.write_config(value)
        job.update(phase='verified', manifest_sha256=manifest_sha, verification_sha256=proof_sha, proof=proof)
        state.update(data_retry_authorized=True, authorized_data_version=5, maximum_additional_data_pushes=1, verified_at_jst=datetime.now(ZoneInfo('Asia/Tokyo')).isoformat(), source_preflight_before_resume=old)
        repair.execution.save(STATE, state)
        teacher['data'] = {'phase':'pending', 'authorized_retry_after_version':4, 'authorization_evidence':str(STATE)}
        teacher['phase'] = 'data_retry_authorized'
        repair.execution.save(teacher_path, teacher)
        repair.execution.record({'execution.corpus_recovery_20261022': {'phase':'verified', 'evidence':str(STATE), 'manifest_sha256':manifest_sha, **proof}, 'execution.teacher_preparation.data':teacher['data'], 'execution.stop_reason':None}, status='running')
        launch_data = True
    if launch_data:
        subprocess.run(['uv', 'run', 'python', str(EXP/'run_teacher_preparation.py'), '--detach'], check=True,
                       env={**os.environ, 'PYTHONDONTWRITEBYTECODE':'1', 'UV_CACHE_DIR':'/tmp/uv-cache'})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['launch','inspect','resume'])
    main(parser.parse_args().action)
