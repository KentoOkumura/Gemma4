"""Prepare, but do not push, the preservation v2 transport correction."""
import ast
import json
import os
import shutil
from pathlib import Path
import jupytext
import build_experiment as build
import run_environment_repair as repair

EXP, ART = repair.EXP, repair.execution.ARTIFACTS
os.environ['RUFF_CACHE_DIR'] = '/tmp/ruff-cache'
with repair.execution.execution_lock(ART/'execution.lock'):
    state_path = ART/'corpus_recovery_run_20261022.json'
    state = json.loads(state_path.read_text())
    assert state['jobs']['corpus_recover']['version'] == 1
    observation = json.loads((ART/'corpus_recovery_observation_20261022.json').read_text())
    assert observation['remote']['status']['status'] == 'ERROR'
    state['jobs']['corpus_recover'].update(phase='blocked', remote_status='ERROR', reason='Kaggle dropped kernel_sources; no v4 corpus was mounted')
    state['retry_requires_user_approval'] = True
    repair.execution.save(state_path,state)
    snapshot = ART/'corpus_recovery_v1_source'
    snapshot.mkdir(exist_ok=True)
    for suffix in ('.py','.ipynb'):
        source = EXP/(EXP.name+'_corpus_recover'+suffix)
        target = snapshot/source.name
        if not target.exists(): shutil.copy2(source,target)
    # Keep v1 runtime config unchanged; the proposed v2 config is a separate artifact.
    config = repair.execution.config()
    entry = config['external_data']['corpus_recovery']
    entry['transport'] = {'catalog_path':'assets/corpus_v4_output_urls.json.gz', 'catalog_sha256':None}
    runtime = config['runtime']['kaggle']['corpus_recover']
    runtime.update(enable_internet=True, machine_shape=None, kernel_sources=[])
    runtime['bootstrap_dependency_files'] = [{'source': str((ART/'private_transport/corpus_v4_output_urls.json.gz').relative_to(build.ROOT)), 'destination':entry['transport']['catalog_path']}]
    repair.execution.save(ART/'corpus_recovery_v2_proposed_config.json',config)
    sections = [build.markdown('# exp005: preserve data v4 results through output API URLs',
        'Retrieve files on Kaggle, verify all sealed task contracts, then save an immutable corpus.'),
        build.markdown('## 1. Imports and pinned configuration'),
        build.code('from __future__ import annotations\nimport gzip\nfrom pathlib import Path\nimport yaml'),
        build.markdown('## 2. File and checkpoint contracts'),
        build.code(build.extract(EXP/'data_pipeline.py',['digest','file_sha','safe_path','save_json','resume_issue'])),
        build.code(build.extract(EXP/'corpus_recovery.py',['preserve_corpus'])),
        build.markdown('## 3. Bounded retrieval with no account credentials'),
        build.code(build.extract(EXP/'corpus_transport.py',['download_corpus_source'])),
        build.markdown('## 4. Verify the version-specific download catalog'),
        build.code('''
if __name__ == "__main__":
    if not Path('/kaggle/working').is_dir():
        raise RuntimeError('Full preservation must run on Kaggle')
    CONFIG = yaml.safe_load(Path('config.yaml').read_text())
    ENTRY = CONFIG['external_data']['corpus_recovery']
    PLAN = ENTRY['plan']
    CATALOG_PATH = Path(ENTRY['transport']['catalog_path'])
    if digest(PLAN) != ENTRY['plan_sha256'] or file_sha(CATALOG_PATH) != ENTRY['transport']['catalog_sha256']:
        raise ValueError('Recovery plan or download catalog changed')
    CATALOG = json.loads(gzip.decompress(CATALOG_PATH.read_bytes()))
    # Do not publish temporary download URLs among output files.
    CATALOG_PATH.unlink()
'''),
        build.markdown('## 5. Retrieve sealed files and verify their contents'),
        build.code('''
if __name__ == "__main__":
    SOURCE = download_corpus_source(CATALOG, Path('/tmp/data_v4_recovery'), PLAN)
    PROOF = preserve_corpus(SOURCE, Path('artifacts/corpus_recovery'), PLAN)
'''),
        build.markdown('## 6. Verification receipt'),
        build.code('''
if __name__ == "__main__":
    print(json.dumps(PROOF), flush=True)
''')]
    build.write_notebook('corpus_recover',sections)
    path = EXP/(EXP.name+'_corpus_recover.py')
    notebook = jupytext.read(path); jupytext.write(notebook,path.with_suffix('.ipynb'))
    assert ast.dump(ast.parse(path.read_text())) == ast.dump(ast.parse('\n'.join(c.source for c in notebook.cells if c.cell_type=='code')))
    repair.execution.record({'execution.corpus_recovery_20261022':{'phase':'blocked','evidence':str(state_path),'reason':state['jobs']['corpus_recover']['reason']},'execution.stop_reason':state['jobs']['corpus_recover']['reason']},status='failed')
    print('v2 transport correction prepared; no additional push')
