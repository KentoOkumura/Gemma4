"""Read saved evidence only; never execute public notebook code or agent commands."""
from __future__ import annotations

import ast
import csv
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BASE = ROOT / 'experiments/exp006_budget_aware_official_tools/artifacts/kaggle_v1/output/artifacts'


def patch_paths(patch):
    return set(re.findall(r'^(?:---|\+\+\+) [ab]/([^\n\t]+)', patch, re.M))


def source_paths(paths):
    return {p for p in paths if not any(x in {'test', 'tests'} for x in Path(p).parts)
            and not Path(p).name.startswith('test_') and not Path(p).name.endswith('_test.py')}


def readout():
    tasks = {r['instance_id']: r for r in map(json.loads, (ROOT/'data/raw/tasks.jsonl').read_text().splitlines())}
    results = json.loads((BASE/'task_results.json').read_text())
    comparison = json.loads((BASE/'comparison.json').read_text())
    pairs = {r['instance_id']: r for r in comparison['pairs']}
    rows, samples = [], {}
    for r in results:
        ident = r['instance_id']
        gold = source_paths(patch_paths(tasks[ident]['patch']))
        pred = source_paths(patch_paths(r['agent_patch']))
        paths = list(BASE.glob(f'tasks/*/agent/attempt_001/traces/trace_{ident}.json'))
        assert len(paths) == 1, ident
        trace = json.loads(paths[0].read_text())
        n = 0; first_edit_ok = None; first_gold_read = None
        errors = Counter(); arg_errors = Counter(); edits = []; legacy_hits = Counter()
        for step in trace['steps']:
            raw = step.get('observation', {}).get('content', '')
            try: obs = json.loads(raw)
            except (ValueError, TypeError): obs = {}
            if not isinstance(obs, dict): obs = {}
            if obs.get('status') == 'error': errors[obs.get('error_type', 'unknown')] += 1
            for call in step.get('tool_calls', []):
                n += 1
                name = call.get('function_name'); args = call.get('arguments', {})
                if any(x in str(raw).lower() for x in ('invalid argument', 'validationerror', 'jsondecodeerror')):
                    legacy_hits[f"{obs.get('status')}:{obs.get('error_type')}"] += 1
                    samples.setdefault(name, {'task': ident, 'arguments': args, 'observation': str(raw)[:1700]})
                    # Code and test output contain Python exception names. They are not tool argument errors.
                    if obs.get('status') != 'ok' and obs.get('error_type') != 'CommandError':
                        arg_errors[name] += 1
                if name in {'edit_file', 'write_file'}:
                    edits.append({'request': n, 'tool': name, 'ok': obs.get('status') == 'ok',
                                  'path': args.get('filepath', args.get('path', args.get('file_path'))) if isinstance(args, dict) else None,
                                  'observation': str(raw)[:350]})
                    if obs.get('status') == 'ok' and first_edit_ok is None: first_edit_ok = n
                if name == 'read_file' and isinstance(args, dict) and obs.get('status') == 'ok':
                    p = str(args.get('filepath', args.get('path', args.get('file_path', '')))).removeprefix('/workspace/').removeprefix('./')
                    if p in gold and first_gold_read is None: first_gold_read = n
        row = {'instance_id': ident, 'repo': r['repo'], 'resolved': r['resolved'],
               'baseline_resolved': pairs[ident]['exp001_resolved'],
               'empty_patch': not bool(r['agent_patch'].strip()),
               'gold_source_paths': sorted(gold), 'patch_source_paths': sorted(pred),
               'patch_overlaps_gold_source_file': bool(gold & pred),
               'first_successful_edit_tool_request': first_edit_ok,
               'first_successful_gold_read_file_request': first_gold_read,
               'argument_errors_by_tool': dict(arg_errors), 'legacy_keyword_matches': dict(legacy_hits), 'tool_error_types': dict(errors),
               'edit_requests': edits, 'trace': str(paths[0].relative_to(ROOT)),
               'trace_sha256': hashlib.sha256(paths[0].read_bytes()).hexdigest()}
        rows.append(row)
    groups = Counter(); groups_pass = Counter()
    for r in rows:
        group = ('empty' if r['empty_patch'] else 'gold_file_overlap' if r['patch_overlaps_gold_source_file'] else 'other_files')
        groups[group] += 1; groups_pass[group] += bool(r['resolved'])
    aggregate_errors = Counter(); aggregate_args = Counter(); aggregate_legacy = Counter()
    for r in rows:
        aggregate_errors.update(r['tool_error_types']); aggregate_args.update(r['argument_errors_by_tool']); aggregate_legacy.update(r['legacy_keyword_matches'])
    summary = {'n': len(rows), 'resolved': sum(bool(r['resolved']) for r in rows),
               'groups': dict(groups), 'resolved_by_group': dict(groups_pass),
               'failed_with_successful_gold_read': sum(not r['resolved'] and r['first_successful_gold_read_file_request'] is not None for r in rows),
               'argument_errors_by_tool': dict(aggregate_args), 'legacy_keyword_matches': dict(aggregate_legacy), 'tool_error_types': dict(aggregate_errors),
               'argument_error_tasks': sum(bool(r['argument_errors_by_tool']) for r in rows),
               'first_edit_ok_groups': {label: {'n': sum(f(r) for r in rows), 'resolved': sum(f(r) and r['resolved'] for r in rows)} for label, f in {
                   'by_request_12': lambda r: r['first_successful_edit_tool_request'] is not None and r['first_successful_edit_tool_request'] <= 12,
                   'after_request_12': lambda r: r['first_successful_edit_tool_request'] is not None and r['first_successful_edit_tool_request'] > 12,
                   'no_successful_edit_tool': lambda r: r['first_successful_edit_tool_request'] is None}.items()},
               'definitions': 'Gold used only for retrospective analysis. File overlap is not root-cause correctness. Request index includes rejected calls, not charged budget count. Successful edit_tool means status ok; shell edits excluded. Early edits correlate with easier tasks; no causal claim.'}
    (HERE/'exp006_readout.json').write_text(json.dumps({'summary': summary, 'argument_error_examples': samples, 'rows': rows}, ensure_ascii=False, indent=2)+'\n')
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    print('ARGUMENT ERROR EXAMPLES', json.dumps(samples, ensure_ascii=False)[:5000])


def literals():
    out = HERE/'bundle_literals'; out.mkdir(exist_ok=True)
    manifest = []
    for record in json.loads((HERE/'notebook_manifest.json').read_text()):
        nb = json.loads((ROOT/record['path']).read_text())
        for i, cell in enumerate(nb.get('cells', [])):
            if cell.get('cell_type') != 'code': continue
            source = ''.join(cell['source'])
            try: tree = ast.parse(source)
            except SyntaxError: continue
            for node in tree.body:
                if not isinstance(node, ast.Assign): continue
                if not any(isinstance(t, ast.Name) and t.id in {'FILES','CANDIDATE_FILES','CONTROL_FILES','REFERENCE_TEXT'} for t in node.targets): continue
                value = node.value
                try:
                    if isinstance(value, ast.Call) and isinstance(value.func, ast.Attribute) and isinstance(value.func.value, ast.Name) and value.func.value.id == 'json' and value.func.attr == 'loads':
                        files = json.loads(ast.literal_eval(value.args[0]))
                    else: files = ast.literal_eval(value)
                except (ValueError, TypeError, SyntaxError): continue
                if not isinstance(files, dict) or not all(isinstance(v, str) for v in files.values()): continue
                name = node.targets[0].id
                dest = out/f"{record['ref'].replace('/', '__')}__{name}.json"
                dest.write_text(json.dumps(files, ensure_ascii=False, indent=2)+'\n')
                manifest.append({'ref': record['ref'], 'cell': i, 'variable': name, 'path': str(dest.relative_to(ROOT)),
                                 'files_sha256': hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()})
    (HERE/'literal_manifest.json').write_text(json.dumps(manifest, indent=2)+'\n')
    print('literal bundles', len(manifest))


if __name__ == '__main__':
    readout()
    literals()
