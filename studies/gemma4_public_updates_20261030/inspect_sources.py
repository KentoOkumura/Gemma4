from __future__ import annotations
import argparse
import html
import json
import re
from pathlib import Path
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]

def txt(value):
    return ''.join(value) if isinstance(value, list) else str(value or '')

def extract():
    records = json.loads((HERE/'notebook_manifest.json').read_text())
    out = HERE/'extracted'
    out.mkdir(exist_ok=True)
    for record in records:
        if not record.get('path'): continue
        path = ROOT / record['path']
        nb = json.loads(path.read_text()) if path.suffix == '.ipynb' else {'cells':[{'cell_type':'code','source':path.read_text()}]}
        sections=[]
        for i,cell in enumerate(nb.get('cells',[])):
            source=txt(cell.get('source'))
            # Avoid emitting huge inline blobs; the original notebook remains archived.
            lines=[line if len(line)<3000 else line[:500]+' [long line omitted]' for line in source.splitlines()]
            sections.append(f'\nCELL {i} {cell["cell_type"]} count={cell.get("execution_count")}\n'+ '\n'.join(lines))
            for output in cell.get('outputs',[]):
                value=output.get('text') or output.get('data',{}).get('text/plain') or output.get('data',{}).get('text/markdown') or output.get('evalue')
                if value: sections.append('OUTPUT\n'+txt(value)[:15000])
        p=out/(record['ref'].replace('/','__')+'.txt')
        p.write_text('\n'.join(sections))
        print(record['ref'], 'cells=',len(nb.get('cells',[])), 'chars=',p.stat().st_size)

def topics(ids):
    for topic_id in ids:
        files=list((ROOT/'docs/discussions/gemma-4-developer-agent').glob(f'*{topic_id}*.md'))
        for file in files:
            print('\nFILE',file.name)
            print(html.unescape(re.sub('<[^>]*>','',file.read_text())))

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('mode',choices=['extract','topics'])
    parser.add_argument('ids',nargs='*')
    args=parser.parse_args()
    if args.mode=='extract': extract()
    else: topics(args.ids)
