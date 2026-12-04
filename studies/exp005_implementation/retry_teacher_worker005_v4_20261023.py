"""Execute the explicitly authorized worker005 v4 once, leaving other workers intact."""
import argparse
import copy
import json
import re
from pathlib import Path

from kaggle.api.kaggle_api_extended import KaggleApi
from inspect_output_inventory import inspect
import run_corpus_parallel_20261023 as chain
import run_partition_retries_20261023 as retries
from retry_teacher_worker005_v3_20261023 import handoff_controller
from data_pipeline import file_sha
from corpus_parallel import parallel_config_digest

KIND = 'data_worker_005'
RECEIPT = chain.ART / 'worker005_v4_retry_20261023.json'
FIX = chain.ART / 'worker005_tokenizer_repair_20261023.json'
AUTHORIZATION = '2026-10-23 user: 005だけ修正版v4を1回実行する（推奨）; other four continue unchanged.'


def source_failed(api, kernel):
    remote = chain.repair.remote_state(api, kernel, 3)
    assert remote['latest_version'] == remote['version'] == 3, 'Version changed; no push'
    assert remote['status']['status'] == 'ERROR'
    assert 'ERRORED_MOUNTING_DATASET' in remote['status'].get('failureMessage', '')
    return remote


def execute():
    assert not RECEIPT.exists(), 'This authorization has a receipt; never resend automatically'
    fix = json.loads(FIX.read_text())
    assert fix['tests_passed'] == 365 and fix['related_root_tests_passed'] == 62
    assert fix['check_exp_passed'] and fix['validate_exp_passed']
    candidate = fix['candidate']
    assert candidate['source_version'] == 3 and candidate['target_version'] == 4
    assert file_sha(chain.EXP / f'{chain.EXP.name}_{KIND}.py') == candidate['source_sha256']
    assert parallel_config_digest(chain.repair.execution.config()) == fix['consumer_config_sha256']
    dataset = json.loads(Path(fix['dataset_registration']).read_text())
    assert dataset['ready'] and dataset['private'] and dataset['version'] == 1
    api = KaggleApi(); api.authenticate()
    assert api.dataset_status(dataset['dataset']) == 'ready'
    kernel = candidate['metadata']['id']
    remote = source_failed(api, kernel)
    inventory = inspect({'kind': KIND, 'kernel': kernel, 'version': 3})
    assert inventory['matches_latest_version'] and inventory['version_status']['status'] == 'ERROR'
    assert not inventory['output_inventory']['files'] and not inventory['output_inventory']['has_more']
    receipt = {'authorization': AUTHORIZATION, 'at_jst': chain.now(), 'phase': 'prepared',
        'kind': KIND, 'kernel': kernel, 'source_version': 3, 'authorized_target_version': 4,
        'source_remote': remote, 'source_inventory': inventory, 'repair_evidence': str(FIX),
        'candidate': candidate, 'push_attempted': False, 'recurring_automation': 'PAUSED'}
    handoff_controller(receipt, RECEIPT)
    try:
        with chain.repair.execution.execution_lock(chain.LOCK), chain.repair.execution.execution_lock(chain.ART / 'execution.lock'):
            state = json.loads(chain.STATE.read_text())
            previous = copy.deepcopy(state['jobs'])
            old = previous[KIND]
            assert old['version'] == 3
            metadata = chain.prepare(KIND)
            assert metadata == candidate['metadata']
            assert metadata['model_sources'] == []
            assert dataset['dataset'] in metadata['dataset_sources']
            assert all(metadata[key] == old['metadata'][key] for key in metadata if key not in {'model_sources', 'dataset_sources'})
            assert metadata['dataset_sources'] == [*old['metadata']['dataset_sources'], dataset['dataset']]
            package = chain.EXP / 'kaggle' / KIND / metadata['code_file']
            assert file_sha(package) == candidate['package_sha256']
            source_failed(api, kernel)
            receipt.update(phase='dispatching', push_attempted=True, attempt_at_jst=chain.now(), metadata=metadata)
            chain.repair.execution.save(RECEIPT, receipt)
            result = chain.repair.execution.make('push-kaggle-notebook', 'NOTEBOOK=' + KIND)
            match = re.search(r'Kernel version (\d+) successfully pushed', result.stdout)
            assert match and int(match[1]) == 4, 'Push outcome uncertain; never repeat automatically'
            receipt.update(phase='pushed', version=4, pushed_at_jst=chain.now())
            chain.repair.execution.save(RECEIPT, receipt)
            old.update(phase='failed', failure_category=fix['failure_category'], failure_evidence=str(FIX), observation=remote)
            state['jobs'][KIND] = {'phase': 'running', 'version': 4, 'kernel': kernel, 'metadata': metadata,
                'pushed_at_jst': receipt['pushed_at_jst'], 'history': [old], 'retry_evidence': str(RECEIPT),
                'additional_retry_authorized': False}
            assert all(state['jobs'][key] == value for key, value in previous.items() if key != KIND)
            chain.save(state)
            chain.repair.execution.event('notebook_started', kind=KIND, kernel=kernel, version=4, metadata=metadata)
            chain.repair.execution.verify_remote_metadata(KIND, metadata, 4)
            observation = chain.repair.remote_state(api, kernel, 4)
            assert observation['latest_version'] == observation['version'] == 4
            receipt.update(phase='started', observation=observation, metadata_verified=True,
                other_worker_state_preserved=True, further_retry_authorized=False)
            state['jobs'][KIND].update(observation=observation, metadata_verified=True)
            chain.save(state)
            chain.repair.execution.record({
                'execution.jobs.data_worker_005.4.retry_of_version': 3,
                'execution.jobs.data_worker_005.4.retry_evidence': str(RECEIPT),
                'execution.corpus_parallel.worker005_tokenizer_repair.phase': 'authorized_v4_pushed_once',
                'execution.corpus_parallel.worker005_tokenizer_repair.additional_retry_pushed': True,
                'execution.corpus_parallel.worker005_tokenizer_repair.retry_evidence': str(RECEIPT),
                'execution.corpus_parallel.worker005_additional_retry_authorized': False,
            }, status='running')
            chain.documents('明示承認に従い005だけ修正版v4を1回開始。固定版tokenizerの小さい入力へ切り替え、他4本の実行・承認済み継続を維持。定期監視PAUSED',
                '[005 v4の実行証拠](artifacts/worker005_v4_retry_20261023.json)で入力検証・起動ログ・新規課題件数を確認する。追加retryは行わない')
            chain.repair.execution.save(RECEIPT, receipt)
    except Exception as error:
        receipt.update(error_type=type(error).__name__, error=str(error)[:1200], attention_required=True)
        chain.repair.execution.save(RECEIPT, receipt)
        raise
    finally:
        assert json.loads(retries.STATE.read_text())['jobs'] == receipt['other_retry_authorizations']
        result = chain.repair.execution.command(['uv', 'run', 'python', str(Path(retries.__file__).resolve()), '--detach', '--resume'])
        receipt.update(controller_resume_requested_at_jst=chain.now(), controller_resume_result=result.stdout.strip())
        chain.repair.execution.save(RECEIPT, receipt)
    print(json.dumps({'kind': KIND, 'version': 4, 'receipt': str(RECEIPT), 'observation': receipt['observation']}, ensure_ascii=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--execute', action='store_true')
    if parser.parse_args().execute:
        execute()
