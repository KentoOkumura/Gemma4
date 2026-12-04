"""Prepare a v5 preservation notebook and five disjoint corpus workers."""
import ast
import copy
import json
import os
import sys

import jupytext
import build_experiment as build

EXP = build.DIRECTORY
sys.path.insert(0, str(EXP))
import run_execution as execution
from corpus_parallel import parallel_config_digest
from data_pipeline import digest, file_sha

os.environ['RUFF_CACHE_DIR'] = '/tmp/ruff-cache'
ART = execution.ARTIFACTS
with execution.execution_lock(ART / 'execution.lock'):
    config = execution.config()
    manifest = json.loads((ART / 'data_v5_end_metadata_20261023/artifacts/corpus/input_manifest.json').read_text())
    checkpoint = json.loads((ART / 'data_v5_end_metadata_20261023/artifacts/corpus/task_audits/tox-dev__sphinx-autodoc-typehints-474/issue_checkpoint.json').read_text())
    old = config['external_data']['corpus_recovery']
    assert file_sha(EXP / (EXP.name + '_data.py')) == checkpoint['contract']['source']
    assert parallel_config_digest(config) == old['consumer_config_sha256']
    plan = {
        'authorization': '2026-10-23 user: 保存出力を再検証して、残り4,311課題の教師生成を再開。時間上限に備えNotebookを分割して並行実行。',
        'source_kernel': 'kentookumura/exp005-external-rebench-edit-sft-data', 'source_version': 5,
        'source_manifest_sha256': file_sha(ART / 'data_v5_end_metadata_20261023/artifacts/corpus/input_manifest.json'),
        'source_config_file_sha256': manifest['config_sha256'], 'revision': manifest['revision'],
        'processed_issues': 908, 'expected_issues': 5219, 'teacher_examples': 447,
        'inherited_issues': 574, 'inherited_manifest_sha256': old['manifest_sha256'],
        'inherited_contract': old['source_contract'],
        'current_contract': {k:v for k,v in checkpoint['contract'].items() if k != 'task'},
        'worker_count': config['external_data']['dependency_kaggle_cpu_slots'],
        'maximum_bytes': old['plan']['maximum_bytes'], 'reserve_bytes': old['plan']['reserve_bytes'],
        'progress_every_files': 250,
    }
    assert plan['worker_count'] == 5
    entry = config['external_data'].get('corpus_parallel', {})
    if entry:
        assert entry['plan'] == plan
    entry.update(plan=plan, plan_sha256=digest(plan), input_root='/kaggle/input',
                 consumer_config_sha256=parallel_config_digest(config))
    entry.setdefault('verification_sha256', None)
    entry.setdefault('partitions_sha256', None)
    entry['preservation_kind'] = 'corpus_saved_v5'
    entry['workers'] = [f'data_worker_{i+1:03d}' for i in range(5)]
    config['external_data']['corpus_parallel'] = entry
    kind = entry['preservation_kind']
    saved_kernel = 'kentookumura/exp005-corpus-v5-preserve'
    runtime = copy.deepcopy(config['runtime']['kaggle']['data'])
    runtime.update(kernel_id=saved_kernel, enable_internet=False, machine_shape=None,
                   model_sources=[], dataset_sources=[], kernel_sources=[plan['source_kernel']],
                   include_experiment_sources=False, bootstrap_files=['config.yaml'])
    config['runtime']['kaggle'][kind] = runtime
    sections = [build.markdown('# exp005: verify and preserve data v5',
        'Verify every saved file, task contract and teacher aggregate, then divide only unprocessed tasks.'),
        build.markdown('## 1. Imports and configuration'),
        build.code('from __future__ import annotations\nfrom pathlib import Path\nimport yaml'),
        build.markdown('## 2. File and checkpoint validation'),
        build.code(build.extract(EXP / 'data_pipeline.py', ['digest','file_sha','safe_path','save_json','resume_issue'])),
        build.code(build.extract(EXP / 'corpus_recovery.py', ['checked_corpus_issue'])),
        build.markdown('## 3. Saved corpus and exact task partition validation'),
        build.code(build.extract(EXP / 'corpus_parallel.py', ['preserve_completed_corpus','locate_corpus_manifest'])),
        build.markdown('## 4. Locate the version-pinned input and verify all files'),
        build.code('''
if __name__ == "__main__":
    if not Path('/kaggle/working').is_dir():
        raise RuntimeError('Full corpus verification must run on Kaggle')
    CONFIG = yaml.safe_load(Path('config.yaml').read_text())
    ENTRY = CONFIG['external_data']['corpus_parallel']
    if digest(ENTRY['plan']) != ENTRY['plan_sha256']:
        raise ValueError('Corpus parallel plan changed')
    SOURCE = locate_corpus_manifest('/kaggle/input', ENTRY['plan']['source_manifest_sha256'])
    print(json.dumps({'stage':'corpus_snapshot_start','source_version':5,'source':str(SOURCE)}),flush=True)
    PROOF = preserve_completed_corpus(SOURCE, Path('artifacts/corpus_saved'), ENTRY['plan'])
'''), build.markdown('## 5. Publish verification and partition counts'),
        build.code('if __name__ == "__main__":\n    print(json.dumps(PROOF),flush=True)')]
    build.write_notebook(kind, sections)
    if kind not in config['experiment']['notebooks']:
        config['experiment']['notebooks'].append(kind)
    original = (EXP / (EXP.name + '_data.py')).read_text()
    for index, kind in enumerate(entry['workers']):
        source = original
        declaration = '    CONSUMER_CONFIG_DIGEST = corpus_config_digest(CONFIG)'
        assert source.count(declaration) == 1
        source = source.replace(declaration, declaration + '\n    PARTITION_CONFIG = verified_corpus_partition_config(CONFIG)', 1)
        old_call = '''    INHERITED_CONTRACTS = attach_corpus_recovery(
        CONFIG, OUTPUT, SPLIT, INPUT_MANIFEST, PACKAGE_DIR, CONSUMER_CONFIG_DIGEST
    )'''
        assert old_call in source
        source = source.replace(old_call, f'''    PARTITION_TASKS, PARTITION = select_corpus_partition(PARTITION_CONFIG, SPLIT, {index})
    INHERITED_CONTRACTS = {{}}
    save_json(OUTPUT / "partition_manifest.json", PARTITION)''', 1)
        source = source.replace('for TASK in SPLIT["tasks"]:', 'for TASK in PARTITION_TASKS:')
        source = source.replace('enumerate(SPLIT["tasks"])', 'enumerate(PARTITION_TASKS)')
        source = source.replace('len(SPLIT["tasks"])', 'len(PARTITION_TASKS)')
        source = source.replace('"source_manifest": INPUT_MANIFEST,', '''"source_manifest": INPUT_MANIFEST,
            "global_expected_issues": len(SPLIT["tasks"]),
            "partition": PARTITION,''', 1)
        source = source.replace(EXP.name + '_data.py', EXP.name + '_' + kind + '.py')
        setup = '# %% [markdown]\n# ## 5. Setup and input checks'
        assert setup in source
        functions = build.markdown('## Verified saved corpus and assigned task range') + build.code(
            build.extract(EXP / 'corpus_parallel.py', ['select_corpus_partition']))
        source = source.replace(setup, functions + '\n' + setup, 1)
        build.write_notebook(kind, [source])
        runtime = copy.deepcopy(config['runtime']['kaggle']['data'])
        runtime.update(kernel_id=f'kentookumura/exp005-teacher-worker-{index+1:03d}',
                       include_experiment_sources=False,
                       bootstrap_files=['config.yaml', EXP.name + '_' + kind + '.py'])
        runtime['kernel_sources'] = [k for k in runtime['kernel_sources'] if k != old['kernel']] + [saved_kernel]
        config['runtime']['kaggle'][kind] = runtime
        if kind not in config['experiment']['notebooks']:
            config['experiment']['notebooks'].append(kind)
    for kind in [entry['preservation_kind'], *entry['workers']]:
        path = EXP / f'{EXP.name}_{kind}.py'
        notebook = jupytext.read(path)
        jupytext.write(notebook, path.with_suffix('.ipynb'))
        assert ast.dump(ast.parse(path.read_text())) == ast.dump(ast.parse('\n'.join(c.source for c in notebook.cells if c.cell_type == 'code')))
    assert parallel_config_digest(config) == entry['consumer_config_sha256']
    execution.write_config(config)
    execution.save(ART / 'corpus_parallel_plan_20261023.json', plan)
    print(json.dumps({'plan_sha256': digest(plan), 'preservation': saved_kernel, 'workers': entry['workers']}))
