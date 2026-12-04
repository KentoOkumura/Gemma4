"""Run only after explicit approval: prepare a read-URL catalog and push v2 once."""
import argparse
import gzip
import json
import re
from pathlib import Path

from kaggle.api.kaggle_api_extended import KaggleApi
from kagglesdk.kernels.types.kernels_api_service import ApiListKernelSessionOutputRequest
import run_environment_repair as repair
from run_corpus_recovery_20261022 import sha, STATE, KIND
from kaggle_outputs import list_output_page
from data_pipeline import digest
from corpus_recovery import corpus_config_digest

EXP, ART = repair.EXP, repair.execution.ARTIFACTS


def main(approval):
    assert approval.strip(), 'Explicit user authorization is required'
    with repair.execution.execution_lock(ART/'execution.lock'):
        state = json.loads(STATE.read_text())
        job = state['jobs'][KIND]
        assert job['phase'] == 'blocked' and job['version'] == 1
        assert not state.get('transport_retry_dispatched'), 'Do not repeat this retry'
        proposed = json.loads((ART/'corpus_recovery_v2_proposed_config.json').read_text())
        entry = proposed['external_data']['corpus_recovery']; plan = entry['plan']
        assert digest(plan) == state['plan_sha256']
        assert corpus_config_digest(proposed) == entry['consumer_config_sha256']
        assert sha(EXP/(EXP.name+'_data.py')) == entry['consumer_source_sha256']
        tests = ART/'corpus_transport_tests_20261022.log'
        match = re.search(r'^(\d+) passed in', tests.read_text(), re.MULTILINE)
        assert match and int(match[1]) >= 286 and 'FAILED' not in tests.read_text()
        checks = ART/'corpus_transport_check_20261022.log'
        validation = ART/'corpus_transport_validate_20261022.log'
        assert 'All checks passed!' in checks.read_text()
        assert 'experiment validation passed (strict)' in validation.read_text()
        api = KaggleApi(); api.authenticate()
        previous = repair.remote_state(api,job['kernel'],1)
        source = repair.remote_state(api,plan['source_kernel'],4)
        assert previous['latest_version'] == 1 and previous['status']['status'] == 'ERROR'
        assert source['latest_version'] == 4 and source['status']['status'] == 'CANCEL_ACKNOWLEDGED'
        assert sha(ART/'teacher_preparation_state.json') == state['previous_teacher_sha256']
        catalog = {'kernel':plan['source_kernel'], 'version':4, 'plan_sha256':digest(plan), 'files':{}}
        owner, slug = plan['source_kernel'].split('/')
        token = None
        with api.build_kaggle_client() as client:
            while True:
                request = ApiListKernelSessionOutputRequest()
                request.user_name, request.kernel_slug = owner,slug
                request.version_label = 'v4'
                api._set_paging(request,200,token)
                response = list_output_page(client.kernels.kernels_api_client,request,proposed['runtime']['kaggle_output_listing'])
                for item in response.files or []:
                    if item.file_name.startswith('artifacts/corpus/'):
                        assert item.file_name not in catalog['files']
                        catalog['files'][item.file_name] = item.url
                assert len(catalog['files']) < 50_000, 'Unexpected output inventory size'
                token = response.next_page_token
                if not token: break
        sealed = {Path(n).parent.name for n in catalog['files'] if n.endswith('/issue_checkpoint.json')}
        assert sealed == {r['instance_id'] for r in plan['observed_results']}
        compressed = gzip.compress(json.dumps(catalog).encode())
        assert len(compressed) <= 8_000_000
        private = ART/'private_transport'; private.mkdir(mode=0o700,exist_ok=True)
        catalog_path = private/'corpus_v4_output_urls.json.gz'
        catalog_path.write_bytes(compressed); catalog_path.chmod(0o600)
        entry['transport']['catalog_sha256'] = sha(catalog_path)
        entry['version'] = 2
        repair.execution.write_config(proposed)
        repair.execution.make('prepare-kaggle-notebooks',f'EXTRA_ARGS=--notebook {KIND} --no-src --run-on-push --kernel-id {job["kernel"]}')
        metadata = json.loads((EXP/'kaggle'/KIND/'kernel-metadata.json').read_text())
        assert metadata['is_private'] and metadata['enable_internet']
        assert not any(metadata[k] for k in ('enable_gpu','enable_tpu','kernel_sources','model_sources','dataset_sources'))
        state['previous_attempts'] = [dict(job)]
        state['transport_retry_dispatched'] = True
        state['transport_retry_authorization'] = approval
        state['transport_catalog'] = {'sha256':sha(catalog_path),'files':len(catalog['files']),'bytes':len(compressed)}
        state['validation'] = {'tests':int(match[1]),'logs_sha256':{str(p):sha(p) for p in (tests,checks,validation)}}
        state['source_sha256'].update({n:sha(EXP/n) for n in (EXP.name+'_corpus_recover.py','corpus_transport.py')})
        state['jobs'][KIND] = {'phase':'dispatching','kernel':job['kernel'],'metadata':metadata}
        repair.execution.save(STATE,state)
        try:
            result = repair.execution.make('push-kaggle-notebook','NOTEBOOK='+KIND)
            match = re.search(r'Kernel version (\d+) successfully pushed',result.stdout)
            assert match and int(match[1])==2, 'Inspect ambiguous result; never repeat push'
            state['jobs'][KIND].update(phase='running',version=2)
            repair.execution.save(STATE,state)
            repair.execution.event('notebook_started',kind=KIND,kernel=job['kernel'],version=2,metadata=metadata)
            repair.execution.verify_remote_metadata(KIND,metadata,2)
            repair.execution.record({'execution.corpus_recovery_20261022.phase':'verifying_partial_output','execution.stop_reason':None},status='running')
        finally:
            catalog_path.unlink(missing_ok=True)
        print(json.dumps({'kind':KIND,'version':2,'catalog_files':len(catalog['files'])}))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--approval-text',required=True)
    main(parser.parse_args().approval_text)
