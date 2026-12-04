"""Read public notebook pages and preserve score/version evidence; no source execution."""
from __future__ import annotations
import json
import re
import time
from datetime import UTC, datetime
from pathlib import Path
import requests
from kaggle import api
HERE=Path(__file__).resolve().parent
OUT=HERE/'public_scores'
OUT.mkdir(exist_ok=True)
rows=api.kernels_list(competition='gemma-4-developer-agent',sort_by='scoreDescending',page_size=40)
records=[r.to_dict(ignore_defaults=False) for r in rows]
(OUT/'score_order.json').write_text(json.dumps({'retrieved_at':datetime.now(UTC).isoformat(),'kernels':records},ensure_ascii=False,indent=2)+'\n')
refs=[r.ref for r in rows[:15]]
for ref in refs:
    response=requests.get('https://www.kaggle.com/code/'+ref,timeout=30)
    path=OUT/(ref.replace('/','__')+'.html')
    path.write_text(response.text)
    hits=[]
    for match in re.finditer(r'bestPublicScore|bestScore|publicScore|competitionScore|Public Score|Best Score|scriptVersionId|kernelId|currentVersionNumber', response.text,re.I):
        hits.append(response.text[max(0,match.start()-100):match.end()+240])
    print(json.dumps({'ref':ref,'http_status':response.status_code,'bytes':len(response.content),'snippets':hits[:15]},ensure_ascii=False),flush=True)
    time.sleep(1)
