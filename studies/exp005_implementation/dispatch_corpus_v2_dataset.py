"""Dispatch the authorized preservation v2 once after its private input is verified."""
import json
import os
import re
import subprocess
from datetime import datetime
from zoneinfo import ZoneInfo

from kaggle.api.kaggle_api_extended import KaggleApi
import run_environment_repair as repair
from corpus_recovery import corpus_config_digest
from run_corpus_recovery_20261022 import ART, EXP, KIND, STATE, sha

with repair.execution.execution_lock(ART/'execution.lock'):
    state = json.loads(STATE.read_text())
    job = state['jobs'][KIND]
    assert job['phase'] == 'dispatching' and not job.get('version')
    assert not state.get('dataset_transport_push_attempted'), 'Inspect any uncertain result; no duplicate push'
    dataset = json.loads((ART/'corpus_catalog_dataset_20261022.json').read_text())
    assert dataset['private'] and dataset['ready'] and dataset['version'] == 1
    config = repair.execution.config(); entry = config['external_data']['corpus_recovery']
    assert dataset['files'][entry['transport']['catalog_filename']]['sha256'] == entry['transport']['catalog_sha256']
    assert corpus_config_digest(config) == entry['consumer_config_sha256']
    assert sha(EXP/(EXP.name+'_data.py')) == entry['consumer_source_sha256']
    assert sha(ART/'teacher_preparation_state.json') == state['previous_teacher_sha256']
    test = ART/'corpus_catalog_tests_20261022.log'; check = ART/'corpus_catalog_check_20261022.log'; validation = ART/'corpus_catalog_validate_20261022.log'
    match = re.search(r'^(\d+) passed in',test.read_text(),re.MULTILINE)
    assert match and int(match[1]) >= 292 and 'FAILED' not in test.read_text()
    assert 'All checks passed!' in check.read_text() and 'experiment validation passed (strict)' in validation.read_text()
    api = KaggleApi(); api.authenticate()
    before = repair.remote_state(api,job['kernel'],1)
    source = repair.remote_state(api,entry['plan']['source_kernel'],4)
    assert before['latest_version'] == 1 and before['status']['status'] == 'ERROR'
    assert source['latest_version'] == 4 and source['status']['status'] == 'CANCEL_ACKNOWLEDGED'
    package = EXP/'kaggle'/KIND
    metadata = json.loads((package/'kernel-metadata.json').read_text())
    assert metadata['id'] == job['kernel'] and metadata['is_private'] and metadata['enable_internet']
    assert not any(metadata[k] for k in ('enable_gpu','enable_tpu','kernel_sources','model_sources'))
    assert metadata['dataset_sources'] == [dataset['dataset']]
    notebook = json.loads((package/metadata['code_file']).read_text())
    for cell in notebook['cells']:
        if cell['cell_type'] == 'code': cell['outputs'] = []
        if isinstance(cell.get('source'),list): cell['source'] = ''.join(cell['source'])
    size = len(json.dumps(notebook).encode())
    assert size < 1_000_000
    job['metadata'] = metadata
    state.update(dataset_transport_push_attempted=True,retry_requires_user_approval=False,
                 catalog_dataset=dataset,package_bytes=size,source_before_v2=source,
                 validation={'tests':int(match[1]),'logs_sha256':{str(p):sha(p) for p in (test,check,validation)}})
    state['source_sha256'].update({n:sha(EXP/n) for n in (EXP.name+'_corpus_recover.py','corpus_transport.py')})
    repair.execution.save(STATE,state)
    env = {**os.environ,'PYTHONPATH':str(EXP.parents[1]/'studies/exp005_implementation/capture_kaggle_http'),
           'KAGGLE_DIAGNOSTIC_ERROR_FILE':str(ART/'corpus_v2_dataset_push_http_error_20261022.json')}
    result = subprocess.run(['make','push-kaggle-notebook','EXP='+EXP.name,'NOTEBOOK='+KIND],env=env,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    (ART/'corpus_v2_dataset_push_20261022.log').write_text(result.stdout)
    assert result.returncode == 0, 'Dispatch unsuccessful: inspect latest version before any action'
    pushed = re.search(r'Kernel version (\d+) successfully pushed',result.stdout)
    assert pushed and int(pushed[1]) == 2
    job.update(phase='running',version=2,at_jst=datetime.now(ZoneInfo('Asia/Tokyo')).isoformat())
    repair.execution.save(STATE,state)
    repair.execution.event('notebook_started',kind=KIND,kernel=job['kernel'],version=2,metadata=metadata)
    repair.execution.verify_remote_metadata(KIND,metadata,2)
    after = repair.remote_state(api,job['kernel'],2)
    assert after['latest_version'] == 2
    state['latest_remote'] = after; repair.execution.save(STATE,state)
    repair.execution.record({'execution.corpus_recovery_20261022.phase':'verifying_partial_output','execution.corpus_recovery_20261022.version':2,'execution.stop_reason':None},status='running')
    print(json.dumps({'version':2,'at_jst':job['at_jst'],'remote':after,'package_bytes':size},ensure_ascii=False))
