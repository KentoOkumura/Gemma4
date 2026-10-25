"""Static comparison only: parse literal public bundle assignments, never execute cells."""
from __future__ import annotations
import ast
from datetime import UTC, datetime
import difflib
import hashlib
import json
from pathlib import Path
import requests
import yaml

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent / 'current_implementation_comparison'
OUT.mkdir(exist_ok=True)
REFS = {
    'budget_aware': ('flexonafft/gemma-4-budget-aware-coding-agent-v2', 357955943),
    'superagent': ('jvnhonglei/gemma-4-superagent-reproduction', 358224038),
}

class IncludeLoader(yaml.SafeLoader):
    pass
IncludeLoader.add_constructor('!include', lambda loader, node: {'include': loader.construct_scalar(node)})

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def literal(node, values):
    if isinstance(node, ast.Name) and node.id in values:
        return values[node.id]
    if isinstance(node, ast.Dict):
        return {literal(k, values): literal(v, values) for k, v in zip(node.keys, node.values)}
    return ast.literal_eval(node)

summary = {'checked_at': datetime.now(UTC).isoformat(), 'public': {}, 'local': {}, 'source_sha256': {}}
for label, (ref, version_id) in REFS.items():
    directory = ROOT / 'docs/notebooks/gemma-4-developer-agent' / ref.replace('/', '__')
    metadata = json.loads((directory / 'kernel-metadata.json').read_text())
    path = directory / metadata['code_file']
    values = {}
    for cell in json.loads(path.read_text())['cells']:
        if cell['cell_type'] != 'code':
            continue
        source = cell['source']
        source = ''.join(source) if isinstance(source, list) else source
        for statement in ast.parse(source).body:
            if not isinstance(statement, ast.Assign):
                continue
            for target in statement.targets:
                if isinstance(target, ast.Name) and target.id in {'SYSTEM_PROMPT', 'FILES'}:
                    values[target.id] = literal(statement.value, values)
    files = values['FILES']
    for name, content in files.items():
        (OUT / (label + '__' + name.replace('/', '__') + '.txt')).write_text(content)
    agent = yaml.load(files['agent.yaml'], Loader=IncludeLoader)
    summary['public'][label] = {'ref': ref, 'version_id': version_id, 'model': agent['model'],
        'tools': agent['tools'], 'sampling': yaml.safe_load(files['configs/sampling.yaml']),
        'evaluation': yaml.safe_load(files['eval_config.yaml'])['evaluation'],
        'prompt_chars': len(values['SYSTEM_PROMPT']),
        'file_sha256': {name: hashlib.sha256(content.encode()).hexdigest() for name, content in files.items()}}
    summary['source_sha256'][str(path.relative_to(ROOT))] = sha(path)
    # Public viewer request pinned to the scored version. No private content or writes.
    owner, slug = ref.split('/')
    response = requests.post('https://www.kaggle.com/api/i/kernels.LegacyKernelsService/GetKernelViewModel',
        json={'authorUserName': owner, 'kernelSlug': slug, 'kernelVersionId': version_id, 'tab': 'code'}, timeout=30)
    response.raise_for_status()
    data = response.json()
    run = data['kernelRun']
    assert run['id'] == version_id
    evidence = {'checked_at': summary['checked_at'], 'ref': ref, 'requested_version_id': version_id,
        'submission': data.get('submission'), 'bestSubmissionScore': data.get('bestSubmissionScore'),
        'kernelRun': {k: run.get(k) for k in ['id', 'kernelId', 'status', 'kernelVersionNumber', 'dateCreated', 'dateEvaluated']}}
    (OUT / (label + '_scored_version.json')).write_text(json.dumps(evidence, ensure_ascii=False, indent=2)+'\n')
    summary['public'][label]['submission'] = data.get('submission')
    print(label, 'scored version:', evidence['kernelRun']['kernelVersionNumber'], flush=True)

for exp in ['exp001_budget_fit_baseline', 'exp004_budget_control_local_edit', 'exp005_external_rebench_edit_sft']:
    path = ROOT / 'experiments' / exp / 'config.yaml'
    config = yaml.safe_load(path.read_text())
    candidate = config.get('candidate', config['agent'])
    summary['local'][exp] = {'model': config['model'], 'tools': candidate.get('tools'),
        'skills': candidate.get('skills', []), 'sampling': config['agent']['sampling'],
        'evaluation': config['agent']['evaluation'], 'control': config.get('control'),
        'comparison': config.get('comparison'), 'prompt_chars': len(candidate['instruction'])}
    (OUT / (exp + '__prompt.txt')).write_text(candidate['instruction'])
    summary['source_sha256'][str(path.relative_to(ROOT))] = sha(path)
for label in REFS:
    public = summary['public'][label]
    parent = summary['local']['exp001_budget_fit_baseline']
    public['matches_exp001'] = {'model': public['model'] == parent['model']['name'],
        'tools': public['tools'] == parent['tools'], 'sampling': public['sampling'] == parent['sampling'],
        'evaluation': public['evaluation'] == parent['evaluation']}
    reference = yaml.safe_load((ROOT / 'experiments/exp001_budget_fit_baseline/config.yaml').read_text())['reference']['file_sha256']
    public['matches_exp001_reference_files'] = {name: value == reference[name] for name, value in public['file_sha256'].items()}
summary['exp005_prompt_identical_to_exp001'] = (
    (OUT / 'exp001_budget_fit_baseline__prompt.txt').read_bytes()
    == (OUT / 'exp005_external_rebench_edit_sft__prompt.txt').read_bytes())
for left, right in [('superagent__prompts__system.md.txt', 'budget_aware__prompts__system.md.txt'),
                    ('exp001_budget_fit_baseline__prompt.txt', 'superagent__prompts__system.md.txt')]:
    diff = ''.join(difflib.unified_diff((OUT / left).read_text().splitlines(True),
        (OUT / right).read_text().splitlines(True), fromfile=left, tofile=right))
    (OUT / (left.split('__')[0] + '_vs_' + right.split('__')[0] + '.diff')).write_text(diff)
for relative in ['experiments/exp004_budget_control_local_edit/skill/SKILL.md',
                 'experiments/exp004_budget_control_local_edit/skill/scripts/control.py',
                 'experiments/exp004_budget_control_local_edit/skill/assets/editor.py',
                 'experiments/exp004_budget_control_local_edit/result.md',
                 'experiments/exp005_external_rebench_edit_sft/SESSION_NOTES.md']:
    summary['source_sha256'][relative] = sha(ROOT / relative)
(OUT / 'comparison.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2)+'\n')
print(json.dumps(summary, ensure_ascii=False, indent=2))
