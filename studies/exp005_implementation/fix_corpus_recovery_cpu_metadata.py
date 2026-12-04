from pathlib import Path
import run_environment_repair as repair
with repair.execution.execution_lock(repair.execution.ARTIFACTS / 'execution.lock'):
    assert not (repair.execution.ARTIFACTS / 'corpus_recovery_run_20261022.json').exists()
    config = repair.execution.config()
    config['runtime']['kaggle']['corpus_recover']['machine_shape'] = None
    repair.execution.write_config(config)
    p = Path('studies/exp005_implementation/build_corpus_recovery_20261022.py')
    p.write_text(p.read_text().replace("settings.pop('machine_shape', None)", "settings['machine_shape'] = None"))
