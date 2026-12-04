"""Apply the user's explicit approval for exactly one worker004 v2 push."""
import argparse
import copy
import json
import re
from datetime import datetime
from zoneinfo import ZoneInfo

from kaggle.api.kaggle_api_extended import KaggleApi
import run_corpus_parallel_20261023 as chain
import run_environment_repair as repair

RECEIPT = chain.ART / 'worker004_v2_retry_20261023.json'
KIND = 'data_worker_004'


def now():
    return datetime.now(ZoneInfo('Asia/Tokyo')).isoformat()


def main(resume_unsubmitted=False):
    from data_pipeline import file_sha
    with repair.execution.execution_lock(chain.LOCK), repair.execution.execution_lock(chain.ART / 'execution.lock'):
        preflight_failure = json.loads(RECEIPT.read_text()) if RECEIPT.exists() else None
        if preflight_failure:
            assert resume_unsubmitted and preflight_failure['phase'] == 'dispatching' and 'version' not in preflight_failure
            assert 'Kaggle metadata validation failed: prepared package is stale; metrics.json differs' in preflight_failure.get('error', '')
        failure = json.loads((chain.ART / 'worker004_mount_failure_20261023.json').read_text())
        candidate = failure['retry_candidate']
        assert candidate['version'] == 2 and candidate['same_package_as_v1']
        state = json.loads(chain.STATE.read_text())
        previous = copy.deepcopy(state['jobs'])
        old = previous[KIND]
        assert old['version'] == 1 and old['phase'] == 'failed'
        metadata = old['metadata']
        package = chain.EXP / 'kaggle' / KIND / metadata['code_file']
        assert file_sha(package) == candidate['package_sha256']
        assert file_sha(chain.EXP / (chain.EXP.name + '_' + KIND + '.py')) == candidate['source_sha256']
        assert json.loads((package.parent / 'kernel-metadata.json').read_text()) == metadata
        api = KaggleApi(); api.authenticate()
        remote = repair.remote_state(api, old['kernel'], 1)
        assert remote['latest_version'] == 1 and remote['status']['status'] == 'ERROR'
        assert 'ERRORED_MOUNTING_DATASET' in remote['status']['failureMessage']
        # Recording the failure updates metrics, which the push validator fingerprints.
        # Refresh that fingerprint without changing the already approved payload.
        assert chain.prepare(KIND) == metadata
        assert file_sha(package) == candidate['package_sha256']
        receipt = {'authorization': '2026-10-23 user: 004だけv2で1回再実行する（推奨）',
                   'at_jst': now(), 'phase': 'dispatching', 'kind': KIND, 'kernel': old['kernel'],
                   'source_version': 1, 'authorized_target_version': 2, 'source_remote': remote,
                   'candidate': candidate, 'metadata': metadata, 'other_workers_before': {
                       k: file_sha(chain.EXP / (chain.EXP.name + '_' + k + '.py'))
                       for k in previous if k.startswith('data_worker_') and k != KIND}}
        if preflight_failure:
            receipt['unsubmitted_preflight_failure'] = preflight_failure
        repair.execution.save(RECEIPT, receipt)
        state['jobs'][KIND].update(retry_authorized=True, retry_target_version=2, retry_evidence=str(RECEIPT))
        chain.save(state)
        try:
            result = repair.execution.make('push-kaggle-notebook', 'NOTEBOOK=' + KIND)
            match = re.search(r'Kernel version (\d+) successfully pushed', result.stdout)
            assert match and int(match[1]) == 2, 'Push outcome uncertain; never repeat automatically'
            receipt.update(phase='pushed', version=2, pushed_at_jst=now())
            repair.execution.save(RECEIPT, receipt)
            state['jobs'][KIND] = {'phase': 'running', 'version': 2, 'kernel': old['kernel'],
                                   'metadata': metadata, 'pushed_at_jst': receipt['pushed_at_jst'],
                                   'history': [old], 'retry_evidence': str(RECEIPT), 'additional_retry_authorized': False}
            assert all(state['jobs'][k] == row for k, row in previous.items() if k != KIND)
            chain.save(state, phase='workers_running_after_worker004_retry')
            repair.execution.event('notebook_started', kind=KIND, kernel=old['kernel'], version=2, metadata=metadata)
            repair.execution.verify_remote_metadata(KIND, metadata, 2)
            observation = repair.remote_state(api, old['kernel'], 2)
            assert observation['latest_version'] == 2
            receipt.update(phase='started', observation=observation, metadata_verified=True,
                           other_workers_state_unchanged=True, finished_at_jst=now())
            repair.execution.save(RECEIPT, receipt)
            state['jobs'][KIND].update(observation=observation, metadata_verified=True)
            chain.save(state)
            repair.execution.record({'execution.corpus_parallel.phase': state['phase'],
                'execution.corpus_parallel.worker004_retry': str(RECEIPT),
                'execution.corpus_parallel.worker004_retry_authorized': False,
                'execution.jobs.data_worker_004.2.retry_of_version': 1,
                'execution.jobs.data_worker_004.2.retry_evidence': str(RECEIPT)}, status='running')
            chain.documents('004はKaggle側のモデル入力接続失敗を受け、明示承認に従い同一条件のv2を1回開始。保存済み成果と他4本のstateを維持。定期監視PAUSED',
                            '004 v2の起動ログと新規課題件数を確認する。v1の失敗をv2へ混ぜず、同症状再発時に追加pushしない。[004 v2の再実行証拠](artifacts/worker004_v2_retry_20261023.json)を参照する')
            print(json.dumps({'kind': KIND, 'version': 2, 'at_jst': now(), 'observation': observation,
                              'other_workers_state_unchanged': True}, ensure_ascii=False))
        except Exception as error:
            receipt.update(error_type=type(error).__name__, error=str(error)[:1000], attention_required=True)
            repair.execution.save(RECEIPT, receipt)
            raise


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--resume-unsubmitted', action='store_true')
    main(parser.parse_args().resume_unsubmitted)
