"""Regenerate active data/inference and a self-contained v4 preservation Notebook."""
import ast
import copy
import hashlib
import json
import os
import sys
from pathlib import Path

import jupytext
import build_experiment as build

EXP = build.DIRECTORY
sys.path.insert(0, str(EXP))
import run_execution as execution
from corpus_recovery import corpus_config_digest
from data_pipeline import digest

os.environ['RUFF_CACHE_DIR'] = '/tmp/ruff-cache'
with execution.execution_lock(execution.ARTIFACTS / 'execution.lock'):
    saved = execution.ARTIFACTS / 'data_v4_before_recovery_20261022'
    config = execution.config()
    plan = json.loads((saved / 'recovery_plan.json').read_text())
    config['external_data']['dependency_preparation_next_source_sha256'] = hashlib.sha256(b'\n'.join(
        (EXP / n).read_bytes() for n in ('prepare_external_dependencies.py', 'environment.py'))).hexdigest()
    kind = 'corpus_recover'
    settings = copy.deepcopy(config['runtime']['kaggle']['deps_merge_001'])
    settings.update(kernel_id='kentookumura/exp005-corpus-v4-preserve', enable_internet=False,
                    enable_gpu=False, enable_tpu=False, dataset_sources=[], model_sources=[],
                    kernel_sources=[plan['source_kernel']])
    settings['machine_shape'] = None
    config['runtime']['kaggle'][kind] = settings
    if kind not in config['experiment']['notebooks']:
        config['experiment']['notebooks'].append(kind)
    config['external_data']['corpus_recovery'] = {
        'plan': plan, 'plan_sha256': digest(plan), 'input_root': '/kaggle/input',
        'source_contract': plan['contract'], 'manifest_sha256': None,
        'consumer_config_sha256': None, 'consumer_source_sha256': None,
        'kernel': settings['kernel_id'], 'version': 1,
    }
    # Consumer config is frozen before runtime mutates mounted input/cache paths.
    config['external_data']['corpus_recovery']['consumer_config_sha256'] = corpus_config_digest(config)
    execution.write_config(config)
    build.build_data()
    build.build_inference()
    sections = [build.markdown('# exp005: preserve sealed teacher results from data v4',
        'Verify every recorded task and file on Kaggle before continuing teacher generation.'),
        build.markdown('## 1. Imports and configuration'),
        build.code('from __future__ import annotations\nfrom pathlib import Path\nimport yaml'),
        build.markdown('## 2. File, task and checkpoint verification'),
        build.code(build.extract(EXP / 'data_pipeline.py', ['digest', 'file_sha', 'safe_path', 'save_json', 'resume_issue'])),
        build.code(build.extract(EXP / 'corpus_recovery.py', ['preserve_corpus'])),
        build.markdown('## 3. Locate the immutable v4 input'), build.code('''
if __name__ == "__main__":
    if not Path('/kaggle/working').is_dir():
        raise RuntimeError('Full corpus preservation must run on Kaggle')
    CONFIG = yaml.safe_load(Path('config.yaml').read_text())
    ENTRY = CONFIG['external_data']['corpus_recovery']
    PLAN = ENTRY['plan']
    if digest(PLAN) != ENTRY['plan_sha256']:
        raise ValueError('Recovery plan changed')
    CANDIDATES = list(Path('/kaggle/input').rglob('split_manifest.json'))
    if len(CANDIDATES) != 1:
        raise ValueError('Expected exactly one v4 corpus input')
    SOURCE = CANDIDATES[0].parent
    print(json.dumps({'stage': 'corpus_recovery_start', 'source': str(SOURCE),
                      'source_version': PLAN['source_version'], 'plan_sha256': digest(PLAN)}), flush=True)
'''), build.markdown('## 4. Verify and preserve complete task results',
        'Keep Sphinx failure evidence separately. Unsealed tasks are not copied.'),
        build.code('''
if __name__ == "__main__":
    PROOF = preserve_corpus(SOURCE, Path('artifacts/corpus_recovery'), PLAN)
'''), build.markdown('## 5. Verification receipt'),
        build.code('''
if __name__ == "__main__":
    print(json.dumps(PROOF), flush=True)
''')]
    build.write_notebook(kind, sections)
    for name in ('data', 'inference', kind):
        path = EXP / f'{EXP.name}_{name}.py'
        notebook = jupytext.read(path)
        jupytext.write(notebook, path.with_suffix('.ipynb'))
        assert ast.dump(ast.parse(path.read_text())) == ast.dump(ast.parse('\n'.join(c.source for c in notebook.cells if c.cell_type == 'code')))
    config['external_data']['corpus_recovery']['consumer_source_sha256'] = hashlib.sha256((EXP / f'{EXP.name}_data.py').read_bytes()).hexdigest()
    execution.write_config(config)
    assert all(hashlib.sha256((execution.ARTIFACTS / n).read_bytes()).hexdigest() == h for n,h in json.loads((saved / 'protected_sha256.json').read_text()).items())
    print(json.dumps({'plan_sha256': digest(plan), 'consumer_source_sha256': config['external_data']['corpus_recovery']['consumer_source_sha256']}))
