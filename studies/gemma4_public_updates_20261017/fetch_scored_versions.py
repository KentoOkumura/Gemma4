"""Preserve score/version fields returned to the public notebook viewer."""
from datetime import UTC, datetime
import json
from pathlib import Path
import time
import requests

out = Path(__file__).resolve().parent / 'public_scores'
refs = [
    'flexonafft/gemma-4-budget-aware-coding-agent-v2',
    'jvnhonglei/gemma-4-superagent-reproduction',
    'honghanhhh/gemma-4-baseline-lb-0-24',
    'lynnsakurai/gemma-4-budget-fit-agent-w-bounded-rescue',
    'dmitriigluzdov/gemma-4-public-agent-ideas-and-evidence',
    'lambdaderta/single-agent-tuning',
]
summary = []
for ref in refs:
    owner, slug = ref.split('/')
    request = {'authorUserName': owner, 'kernelSlug': slug, 'kernelVersionId': 0, 'tab': 'code'}
    response = requests.post('https://www.kaggle.com/api/i/kernels.LegacyKernelsService/GetKernelViewModel',
                             json=request, timeout=30)
    if response.status_code != 200:
        print(ref, response.status_code, response.text[:200], flush=True)
        break
    data = response.json()
    (out / (ref.replace('/', '__') + '_viewer.json')).write_text(json.dumps({
        'retrieved_at': datetime.now(UTC).isoformat(), 'request': request, 'data': data}, ensure_ascii=False, indent=2) + '\n')
    row = {'ref': ref, 'bestSubmissionScore': data.get('bestSubmissionScore'), 'submission': data.get('submission'),
           'kernel': {k: v for k, v in data.get('kernel', {}).items() if k in [
               'id', 'title', 'updatedTime', 'bestPublicScore', 'versionNumber', 'scriptVersionId']},
           'kernelRun': {k: v for k, v in data.get('kernelRun', {}).items() if k in [
               'id', 'versionNumber', 'scriptVersionId', 'status', 'scriptVersion', 'kernelVersionId']}}
    summary.append(row)
    print(json.dumps(row, ensure_ascii=False), flush=True)
    time.sleep(0.5)
(out / 'scored_versions_summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2)+'\n')
