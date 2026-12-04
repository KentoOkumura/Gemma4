"""Install verified input config without dispatching any Kaggle Notebook."""
import copy
import json
from pathlib import Path

import yaml
import run_corpus_parallel_20261023 as chain
import run_partition_retries_20261023 as retries
from retry_teacher_worker005_v3_20261023 import handoff_controller
from data_pipeline import file_sha
from corpus_parallel import parallel_config_digest

ART, EXP = chain.ART, chain.EXP
REPORT = ART / 'worker005_tokenizer_repair_20261023.json'
STAGED = ART / 'worker005_tokenizer_config_20261023.yaml'


def main():
    if REPORT.exists():
        previous = json.loads(REPORT.read_text())
        assert previous['phase'] == 'config_rolled_back' and previous['additional_retry_pushed'] is False
        archived = REPORT.with_name('worker005_tokenizer_config_rollback_20261023.json')
        assert not archived.exists(), 'Do not repeat config promotion without investigating another failure'
        REPORT.rename(archived)
    build = json.loads((ART / 'worker005_tokenizer_repair_build_20261023.json').read_text())
    dataset = json.loads((ART / 'teacher_tokenizer_dataset_registration_20261023.json').read_text())
    assert dataset['ready'] and dataset['private'] and dataset['version'] == 1
    assert file_sha(STAGED) == build['staged_config_sha256']
    before_config = (EXP / 'config.yaml').read_bytes()
    assert file_sha(EXP / 'config.yaml') == build['original_config_sha256']
    assert parallel_config_digest(yaml.safe_load(STAGED.read_text())) == build['consumer_config_sha256']
    receipt = {**build, 'phase': 'prepared', 'fix': '005 uses exact tokenizer files in a small private Dataset instead of mounting complete model weights',
        'dataset_registration': str(ART / 'teacher_tokenizer_dataset_registration_20261023.json'),
        'no_kaggle_cancel': True, 'additional_retry_authorized': False, 'recurring_automation': 'PAUSED'}
    handoff_controller(receipt, REPORT)
    try:
        with chain.repair.execution.execution_lock(chain.LOCK), chain.repair.execution.execution_lock(ART / 'execution.lock'):
            retry_state = json.loads(retries.STATE.read_text())
            current = json.loads(chain.STATE.read_text())
            previous_jobs = copy.deepcopy(current['jobs'])
            (EXP / 'config.yaml').write_bytes(STAGED.read_bytes())
            checked = {}
            for kind in build['other_worker_source_sha256']:
                metadata = chain.prepare(kind)
                assert metadata == previous_jobs[kind]['metadata']
                package = EXP / 'kaggle' / kind / metadata['code_file']
                assert file_sha(package) == retry_state['jobs'][kind]['package_sha256']
                assert file_sha(EXP / f'{EXP.name}_{kind}.py') == retry_state['jobs'][kind]['fixed_source_sha256']
                checked[kind] = {'metadata_unchanged': True, 'package_sha256': file_sha(package), 'source_sha256': build['other_worker_source_sha256'][kind]}
            metadata = chain.prepare('data_worker_005')
            assert metadata['model_sources'] == [] and dataset['dataset'] in metadata['dataset_sources']
            package = EXP / 'kaggle/data_worker_005' / metadata['code_file']
            for kind in [*checked, 'data_worker_005']:
                chain.repair.execution.command(['uv', 'run', 'python', 'scripts/validate_kaggle_metadata.py',
                    '--package-dir', str(EXP / 'kaggle' / kind)])
            assert json.loads(chain.STATE.read_text())['jobs'] == previous_jobs
            assert json.loads(retries.STATE.read_text())['jobs'] == retry_state['jobs']
            receipt.update(phase='repair_prepared_retry_not_pushed', config_promoted_at_jst=chain.now(),
                other_worker_packages=checked, candidate={'kind': 'data_worker_005', 'source_version': 3,
                'target_version': 4, 'metadata': metadata, 'package_sha256': file_sha(package),
                'source_sha256': file_sha(EXP / f'{EXP.name}_data_worker_005.py')},
                other_worker_state_preserved=True)
            chain.repair.execution.save(REPORT, receipt)
    except Exception as error:
        # Roll back only the config changed by this operation, preserving remote jobs and retry state.
        (EXP / 'config.yaml').write_bytes(before_config)
        receipt.update(phase='config_rolled_back', error_type=type(error).__name__, error=str(error)[:1000])
        chain.repair.execution.save(REPORT, receipt)
        raise
    finally:
        assert json.loads(retries.STATE.read_text())['jobs'] == receipt['other_retry_authorizations']
        result = chain.repair.execution.command(['uv', 'run', 'python', str(Path(retries.__file__).resolve()), '--detach', '--resume'])
        receipt.update(controller_resume_requested_at_jst=chain.now(), controller_resume_result=result.stdout.strip())
        chain.repair.execution.save(REPORT, receipt)
    print(json.dumps({'phase': receipt['phase'], 'report': str(REPORT), 'other_packages_unchanged': len(receipt['other_worker_packages']),
        'additional_retry_pushed': False}, ensure_ascii=False))


if __name__ == '__main__':
    main()
