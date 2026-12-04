"""Limit data bootstrap to the unchanged self-contained source and its configuration."""
import json
import run_environment_repair as repair
from corpus_recovery import corpus_config_digest
from run_corpus_recovery_20261022 import ART, EXP, sha

with repair.execution.execution_lock(ART/'execution.lock'):
    config = repair.execution.config()
    entry = config['external_data']['corpus_recovery']
    before = corpus_config_digest(config)
    source = sha(EXP/(EXP.name+'_data.py'))
    assert before == entry['consumer_config_sha256'] and source == entry['consumer_source_sha256']
    data = config['runtime']['kaggle']['data']
    data.update(include_experiment_sources=False,bootstrap_files=['config.yaml',EXP.name+'_data.py'])
    assert corpus_config_digest(config) == before
    repair.execution.write_config(config)
    repair.execution.save(ART/'data_v5_package_compaction_20261022.json',{
        'previous_serialized_bytes':1070166,'consumer_config_sha256':before,'consumer_source_sha256':source,
        'bootstrap_files':data['bootstrap_files'],'reason':'SaveKernel requires source below 1MB; remove unrelated experiment helpers only'})
    print('Data source and consumer contract unchanged; bootstrap file selection updated')
