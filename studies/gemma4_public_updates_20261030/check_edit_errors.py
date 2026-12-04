"""Inspect saved traces without executing generated commands or changing experiments."""
import hashlib
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
old = json.loads((ROOT / 'studies/gemma4_public_updates_20261026/exp006_readout.json').read_text())
rows = []
examples = []
for row in old['rows']:
    path = ROOT / row['trace']
    assert hashlib.sha256(path.read_bytes()).hexdigest() == row['trace_sha256']
    trace = json.loads(path.read_text())
    errors = Counter()
    by_tool = Counter()
    repeats = Counter()
    for index, step in enumerate(trace['steps']):
        raw = step.get('observation', {}).get('content', '')
        try:
            obs = json.loads(raw)
        except (ValueError, TypeError):
            continue
        if not isinstance(obs, dict) or obs.get('status') == 'ok':
            continue
        error = str(obs.get('error', ''))
        if 'mandatory input parameters are not present' in error:
            kind = 'missing_required_arguments'
        elif obs.get('error_type') == 'FileEditError':
            kind = 'file_edit_error'
        else:
            continue
        errors[kind] += 1
        for call in step.get('tool_calls', []):
            by_tool[f"{kind}:{call['function_name']}"] += 1
            repeats[json.dumps({'name': call['function_name'],
                                'arguments': call.get('arguments')}, sort_keys=True)] += 1
        if len(examples) < 12:
            examples.append({'task': row['instance_id'], 'step': index,
                             'kind': kind, 'observation': obs})
    rows.append({k: row[k] for k in ['instance_id', 'repo', 'resolved', 'empty_patch']} | {
        'errors': dict(errors), 'by_tool': dict(by_tool),
        'max_identical_error_call_repetitions': max(repeats.values(), default=0)})

summary = {}
for kind in ['missing_required_arguments', 'file_edit_error']:
    affected = [r for r in rows if r['errors'].get(kind)]
    summary[kind] = {'observations': sum(r['errors'][kind] for r in affected),
                     'tasks': len(affected), 'resolved': sum(r['resolved'] for r in affected),
                     'empty_patch': sum(r['empty_patch'] for r in affected)}
affected = [r for r in rows if r['errors']]
summary['either'] = {'tasks': len(affected), 'resolved': sum(r['resolved'] for r in affected),
                   'empty_patch': sum(r['empty_patch'] for r in affected)}
summary['by_tool'] = dict(sum((Counter(r['by_tool']) for r in rows), Counter()))
summary['identical_error_call_repeated_3_plus_tasks'] = sum(
    r['max_identical_error_call_repetitions'] >= 3 for r in rows)
out = {'summary': summary, 'rows': rows, 'examples': examples,
       'limitations': 'Post-hoc associations, not causal or recoverable-task counts. '
       'Missing-argument observation strings were absent from the old keyword classifier. '
       'One observation is counted once even if multiple tool calls are attached.'}
(HERE / 'edit_errors.json').write_text(json.dumps(out, ensure_ascii=False, indent=2) + '\n')
print(json.dumps(summary, indent=2))
