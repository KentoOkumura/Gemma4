"""Record the BM25 input-format check and inspect a newly found public notebook."""
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
import numpy as np

root = Path(__file__).resolve().parents[2]
here = Path(__file__).resolve().parent
stem = 'requests_1b40fdd004bfc8ba5301bcf8a6908264e9b6b877'
graph_path = root / f'data/raw/graphs/{stem}.json'
embedding_path = root / f'data/raw/embeddings/{stem}.npz'
graph = json.loads(graph_path.read_text())
with np.load(embedding_path, allow_pickle=False) as emb:
    first = emb.files[0]
    vec = emb[first]
    result = {'checked_at': datetime.now(UTC).isoformat(), 'task': 'requests_7205',
              'graph_nodes': len(graph['nodes']), 'embedding_keys': len(emb.files),
              'first_key': first, 'first_array_shape': list(vec.shape),
              'notebook_length_check_fails': len(graph['nodes']) != len(vec),
              'graph_sha256': hashlib.sha256(graph_path.read_bytes()).hexdigest(),
              'embedding_sha256': hashlib.sha256(embedding_path.read_bytes()).hexdigest(),
              'scope': 'input format check only; public notebook cells and performance evaluation were not executed'}
(here / 'bm25_input_format_check.json').write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n')
print(json.dumps(result, ensure_ascii=False, indent=2))
ref = 'jvnhonglei/gemma-4-superagent-reproduction'
directory = root / 'docs/notebooks/gemma-4-developer-agent' / ref.replace('/', '__')
metadata = json.loads((directory / 'kernel-metadata.json').read_text())
path = directory / metadata['code_file']
notebook = json.loads(path.read_text())
sections = []
for i, cell in enumerate(notebook['cells']):
    source = cell.get('source', '')
    source = ''.join(source) if isinstance(source, list) else source
    sections.append(f'\nCELL {i} {cell["cell_type"]}\n{source}')
text = '\n'.join(sections)
(here / 'extracted' / (ref.replace('/', '__')+'.txt')).write_text(text)
record = {'ref': ref, 'retrieved_at': datetime.now(UTC).isoformat(), 'path': str(path.relative_to(root)),
          'sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
          'score_evidence': 'studies/gemma4_public_updates_20261017/public_scores/scored_versions_summary.json'}
(directory / 'retrieval_20261017.json').write_text(json.dumps(record, ensure_ascii=False, indent=2)+'\n')
print(text)
