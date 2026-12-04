"""Read-only public Kaggle source collection. Downloaded cells are never executed."""
from __future__ import annotations
import argparse
import csv
import hashlib
import json
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
COMP = 'gemma-4-developer-agent'
sys.path.insert(0, str(ROOT / '.agents/skills/kaggle-notebook-fetch/scripts'))
from fetch_top_notebooks import pull_kernel

def save(name, data):
    (HERE / name).write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')

def cli(*args):
    result = subprocess.run([sys.executable, '-m', 'kaggle', *args], text=True, capture_output=True, check=True)
    return result.stdout

def csv_rows(raw, first_column):
    lines = raw.splitlines()
    start = next((i for i, line in enumerate(lines) if line.startswith(first_column + ',')), None)
    if start is None:
        raise ValueError('CSV header missing: ' + first_column)
    return list(csv.DictReader(lines[start:]))

def listings():
    notebooks, topics = {}, []
    for sort, pages in [('dateRun', 5), ('scoreDescending', 2), ('voteCount', 1)]:
        rows = []
        for page in range(1, pages + 1):
            raw = cli('kernels', 'list', '--competition', COMP, '--sort-by', sort, '--page-size', '100', '--page', str(page), '-v')
            (HERE / f'notebooks_{sort}_{page}.csv').write_text(raw)
            batch = [r for r in csv_rows(raw, 'ref') if '/' in r.get('ref', '')]
            rows.extend(batch)
            time.sleep(2)
            if len(batch) < 100:
                break
        notebooks[sort] = rows
    seen = set()
    for page in range(1, 16):
        raw = cli('competitions', 'topics', 'list', COMP, '--sort-by', 'recent', '--page', str(page), '-v')
        (HERE / f'topics_recent_{page}.csv').write_text(raw)
        rows = [r for r in csv_rows(raw, 'id') if str(r.get('id', '')).isdigit()]
        new = [r for r in rows if r['id'] not in seen]
        if not new:
            break
        topics.extend(new)
        seen.update(r['id'] for r in new)
        time.sleep(2)
        if 'Next Page Token =' not in raw:
            break
    save('listings.json', {'retrieved_at': datetime.now(UTC).isoformat(), 'notebooks': notebooks, 'topics': topics})
    print(json.dumps({'notebooks': {k: len(v) for k,v in notebooks.items()}, 'topics': len(topics)}), flush=True)
    for row in topics:
        if row.get('postDate', '') >= '2026-10-17':
            print(row['id'], row['postDate'], row['title'], flush=True)
    print('TOP VOTES', flush=True)
    for row in notebooks['voteCount'][:25]:
        print(row['ref'], row['lastRunTime'], row['totalVotes'], flush=True)

def notebooks():
    selection = json.loads((HERE / 'selection.json').read_text())
    listing = json.loads((HERE / 'listings.json').read_text())
    by_ref = {r['ref']: r for rows in listing['notebooks'].values() for r in rows}
    records = []
    for ref in selection['notebooks']:
        base = ROOT / 'docs/notebooks' / COMP
        target = base / ref.replace('/', '__')
        # Preserve earlier snapshots; refresh already archived refs under a dated subfolder.
        out = base if not (target / 'kernel-metadata.json').exists() else target / 'snapshots/20261030'
        if out != base:
            out.mkdir(parents=True, exist_ok=True)
            proc = subprocess.run([sys.executable, '-m', 'kaggle', 'kernels', 'pull', ref, '-p', str(out), '-m'], text=True, capture_output=True)
            result = f'pulled {ref}' if proc.returncode == 0 else proc.stdout + proc.stderr
            target = out
        else:
            result = pull_kernel(ref, out, force=False, dry_run=False, retries=1)
        print(result, flush=True)
        record = {'ref': ref, 'url': f'https://www.kaggle.com/code/{ref}', 'retrieved_at': datetime.now(UTC).isoformat(), 'listing': by_ref.get(ref), 'result': result}
        if (target / 'kernel-metadata.json').exists():
            meta = json.loads((target / 'kernel-metadata.json').read_text())
            code = target / meta['code_file']
            record.update(path=str(code.relative_to(ROOT)), sha256=hashlib.sha256(code.read_bytes()).hexdigest())
            (target / 'retrieval_20261030.json').write_text(json.dumps(record, ensure_ascii=False, indent=2)+'\n')
        records.append(record)
        save('notebook_manifest.json', records)
        if '429' in result:
            break
        time.sleep(4)

def discussions():
    selection = json.loads((HERE / 'selection.json').read_text())
    records = []
    for topic in selection['topics']:
        proc = subprocess.run(['make', 'archive-kaggle-discussions', f'EXTRA_ARGS=--topic-id {topic} --output-dir docs/discussions/{COMP} --force'], text=True, capture_output=True)
        record = {'id': topic, 'retrieved_at': datetime.now(UTC).isoformat(), 'returncode': proc.returncode, 'result': proc.stdout + proc.stderr}
        records.append(record)
        save('discussion_manifest.json', records)
        print(topic, record['result'][-500:], flush=True)
        if '429' in record['result']:
            break
        time.sleep(4)

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=['listings', 'notebooks', 'discussions'])
    mode = parser.parse_args().mode
    if mode == 'listings': listings()
    elif mode == 'notebooks': notebooks()
    else: discussions()
