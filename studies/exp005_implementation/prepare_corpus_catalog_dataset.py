"""Move the small catalog out of the Notebook body; do not push a Notebook."""
import ast
import base64
import io
import gzip
import hashlib
import json
import os
import zipfile

import jupytext
import build_experiment as build
import run_environment_repair as repair
from run_corpus_recovery_20261022 import ART, EXP, KIND, STATE, sha

os.environ['RUFF_CACHE_DIR'] = '/tmp/ruff-cache'
with repair.execution.execution_lock(ART/'execution.lock'):
    state = json.loads(STATE.read_text())
    assert state['jobs'][KIND]['phase'] == 'dispatching'
    config = repair.execution.config()
    entry = config['external_data']['corpus_recovery']
    directory = ART/'private_transport/catalog_dataset'
    directory.mkdir(mode=0o700,parents=True,exist_ok=True)
    name = 'corpus_v4_output_urls.json.gz'
    notebook = json.loads((EXP/'kaggle'/KIND/(EXP.name+'_'+KIND+'.ipynb')).read_text())
    for cell in ([] if (directory/name).exists() else notebook['cells']):
        source = ''.join(cell.get('source',[]))
        if '_KAGGLE_SUPPORT_ZIP_B64 =' not in source:
            continue
        for node in ast.parse(source).body:
            if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id == '_KAGGLE_SUPPORT_ZIP_B64' for t in node.targets):
                with zipfile.ZipFile(io.BytesIO(base64.b64decode(ast.literal_eval(node.value)))) as archive:
                    (directory/name).write_bytes(archive.read('assets/'+name))
    (directory/name).chmod(0o600)
    assert sha(directory/name) == state['transport_catalog']['sha256']
    manifest = {'source_kernel':entry['plan']['source_kernel'],'source_version':4,'plan_sha256':entry['plan_sha256'],'files':{name:sha(directory/name)}}
    repair.execution.save(directory/'input_manifest.json',manifest)
    dataset = 'kentookumura/exp005-corpus-v4-catalog-20261022'
    repair.execution.save(directory/'dataset-metadata.json',{'id':dataset,'title':'exp005 corpus v4 catalog 20261022','licenses':[{'name':'other'}]})
    entry['transport'].pop('catalog_path',None)
    entry['transport'].update(catalog_filename=name.removesuffix('.gz'),dataset=dataset,
        catalog_compression='none',catalog_sha256=hashlib.sha256(gzip.decompress((directory/name).read_bytes())).hexdigest())
    config['runtime']['kaggle'][KIND].update(bootstrap_dependency_files=[],dataset_sources=[dataset])
    repair.execution.write_config(config)
    sections = [build.markdown('# exp005: preserve data v4 results through output API URLs','Retrieve files on Kaggle and verify every sealed task before reuse.'),
        build.markdown('## 1. Imports and pinned configuration'),build.code('from __future__ import annotations\nfrom pathlib import Path\nimport yaml'),
        build.markdown('## 2. File and checkpoint contracts'),build.code(build.extract(EXP/'data_pipeline.py',['digest','file_sha','safe_path','save_json','resume_issue'])),
        build.code(build.extract(EXP/'corpus_recovery.py',['preserve_corpus'])),
        build.markdown('## 3. Verified private catalog and bounded retrieval'),build.code(build.extract(EXP/'corpus_transport.py',['read_corpus_catalog','download_corpus_source'])),
        build.markdown('## 4. Validate version-specific inputs'),build.code('''
if __name__ == "__main__":
    if not Path('/kaggle/working').is_dir():
        raise RuntimeError('Full preservation must run on Kaggle')
    CONFIG = yaml.safe_load(Path('config.yaml').read_text())
    ENTRY = CONFIG['external_data']['corpus_recovery']
    PLAN = ENTRY['plan']
    if digest(PLAN) != ENTRY['plan_sha256']:
        raise ValueError('Recovery plan changed')
    CATALOG = read_corpus_catalog(Path('/kaggle/input'), ENTRY['transport'])
    print(json.dumps({'stage':'corpus_catalog_verified','files':len(CATALOG['files'])}), flush=True)
'''),build.markdown('## 5. Retrieve, preserve, and verify sealed results'),build.code('''
if __name__ == "__main__":
    SOURCE = download_corpus_source(CATALOG, Path('/tmp/data_v4_recovery'), PLAN)
    PROOF = preserve_corpus(SOURCE, Path('artifacts/corpus_recovery'), PLAN)
'''),build.markdown('## 6. Verification receipt'),build.code('''
if __name__ == "__main__":
    print(json.dumps(PROOF), flush=True)
''')]
    build.write_notebook(KIND,sections)
    path = EXP/(EXP.name+'_'+KIND+'.py')
    notebook = jupytext.read(path); jupytext.write(notebook,path.with_suffix('.ipynb'))
    assert ast.dump(ast.parse(path.read_text())) == ast.dump(ast.parse('\n'.join(c.source for c in notebook.cells if c.cell_type=='code')))
    print(json.dumps({'catalog_bytes':(directory/name).stat().st_size,'dataset':dataset,'notebook_pushed':False}))
