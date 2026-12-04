"""Recalculate small published result tables without executing downloaded code."""
import csv
import hashlib
import json
import zipfile
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
bundle = ROOT/'experiments/exp006_budget_aware_official_tools/artifacts/submission_v1/submission.zip'
with zipfile.ZipFile(bundle) as archive:
    files = {i.filename: archive.read(i).decode() for i in archive.infolist() if not i.is_dir()}
files_sha = hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()
assert files_sha == '56010e9e9d4c7f33856ce49d12ec3edae5c912261986e999a4aa989b3cd463cb'
csv_path = HERE/'public_config_draws/public_config_draws.csv'
rows = list(csv.DictReader(csv_path.open()))
same = [r for r in rows if r['files_sha256'] == files_sha]
assert len(same) == 8
following = [r for r in same if r['notebook_ref'] != 'flexonafft/gemma-4-budget-aware-coding-agent-v2']
assert sorted(int(r['tasks_of_58']) for r in following) == [7, 7, 8, 9, 10, 10, 10]
out = {'bundle_files_sha256': files_sha, 'bundle_path': str(bundle.relative_to(ROOT)),
       'source_csv_sha256': hashlib.sha256(csv_path.read_bytes()).hexdigest(),
       'same_file_draws': same, 'subsequent_displayed_scores': [r['public_score'] for r in following],
       'subsequent_mean_solved_assuming_58': sum(int(r['tasks_of_58']) for r in following)/len(following),
       'caveat': 'Scores are participant-collected historical observations; 58 is inferred, not independently host-confirmed. Dataset has two author self-reported rows without submission IDs. No fresh independent scored-version API verification on 2026-10-26.'}
out['gemmaloc'] = {}
for name, expected in [('repair-runs.json', {'lexical': 21, 'rerank': 24, 'oracle': 24}),
                       ('repair-runs-kaggle.json', {'lexical': 4, 'rerank': 3, 'oracle': 4})]:
    path = HERE/'gemmaloc'/name
    data = json.loads(path.read_text())
    runs = data['rows'] if isinstance(data, dict) else data
    counts = dict(Counter(r['arm'] for r in runs if r['resolved']))
    assert counts == expected
    assert len({r['id'] for r in runs}) == 13
    out['gemmaloc'][name] = {'rows': len(runs), 'tasks': 13,
                             'runs_per_arm': dict(Counter(r['arm'] for r in runs)),
                             'resolved': counts, 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
(HERE/'verified_public_results.json').write_text(json.dumps(out, ensure_ascii=False, indent=2)+'\n')
print('Verified file identity, 8 historical score rows, and 234 cached GemmaLoc repair runs.')
