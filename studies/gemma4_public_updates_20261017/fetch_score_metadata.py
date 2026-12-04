"""Read the public-page kernel metadata endpoint; never access private kernels."""
from datetime import UTC, datetime
import json
from pathlib import Path
import re
import time
import requests

out = Path(__file__).resolve().parent / 'public_scores'
rows = json.loads((out / 'score_order.json').read_text())['kernels']
session = requests.Session()
for row in rows[:22]:
    ref = row['ref']
    html_path = out / (ref.replace('/', '__') + '.html')
    if not html_path.exists():
        page = session.get('https://www.kaggle.com/code/' + ref, timeout=30)
        page.raise_for_status()
        html_path.write_text(page.text)
    match = re.search(r'open-graph/images/Notebooks/(\d+)', html_path.read_text())
    if not match:
        print('No public kernel ID:', ref, flush=True)
        continue
    kernel_id = int(match.group(1))
    request = {'kernelIds': [kernel_id], 'wantOutputFiles': False,
               'unauthorizedAccessBehavior': 'RETURN_NOTHING', 'deletedAccessBehavior': 'RETURN_NOTHING',
               'excludeResultsFilesOutputs': True, 'includeInvalidDataSources': False, 'outputFileTypes': []}
    response = session.post('https://www.kaggle.com/api/i/kernels.KernelsService/GetKernelListDetails',
                            json=request, timeout=30)
    if response.status_code != 200:
        print(json.dumps({'ref': ref, 'status': response.status_code, 'body': response.text[:400]}), flush=True)
        break
    try:
        data = response.json()
    except ValueError:
        print(json.dumps({'ref': ref, 'status': response.status_code, 'non_json': response.text[:150]}), flush=True)
        break
    (out / (ref.replace('/', '__') + '_score.json')).write_text(
        json.dumps({'retrieved_at': datetime.now(UTC).isoformat(), 'request': request, 'data': data}, ensure_ascii=False, indent=2) + '\n')
    kernel = (data.get('kernels') or [{}])[0]
    print(json.dumps({'ref': ref, 'data': {k: v for k, v in kernel.items() if k not in ['dataSources','categories','outputFiles','author']}}, ensure_ascii=False), flush=True)
    time.sleep(0.5)
