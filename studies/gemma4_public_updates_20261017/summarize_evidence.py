"""Summarize downloaded evidence without executing any external source code."""
from __future__ import annotations
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
listing=json.loads((HERE/'listings.json').read_text())
notebooks=json.loads((HERE/'notebook_manifest.json').read_text())
discussions=json.loads((HERE/'discussion_manifest.json').read_text())
result=json.loads((HERE/'outputs/denpugovkin/qlora_result.json').read_text())
keys=['before_eval_loss','after_eval_loss','training_loss','train_examples','eval_examples','train_seconds','peak_gpu_gib','parameters','versions','model_origin','archive_audit','validation_note']
summary={k:result[k] for k in keys if k in result}
summary['upstream_experiment_label']=result['experiment']
summary['local_experiment_warning']='Labels exp004/exp005/exp006 in this source belong to the notebook author, not this repository.'
summary['source']=str((HERE/'outputs/denpugovkin/qlora_result.json').relative_to(ROOT))
(HERE/'qlora_summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
prior={row['ref'] for row in json.loads((ROOT/'studies/gemma4_rl_public_survey_20261014/notebook_search.json').read_text()).get('RL',[])}
files=[]
for path in sorted((HERE/'outputs').rglob('*')):
    if path.is_file(): files.append({'path':str(path.relative_to(ROOT)), 'size_bytes':path.stat().st_size,'sha256':hashlib.sha256(path.read_bytes()).hexdigest()})
for rec in discussions:
    for path in sorted((ROOT/'docs/discussions/gemma-4-developer-agent').glob(f'*{rec["id"]}*.json')):
        rec['snapshot_path']=str(path.relative_to(ROOT)); rec['sha256']=hashlib.sha256(path.read_bytes()).hexdigest()
        data=json.loads(path.read_text())
        # Archive wrapper preserves API payload under snapshot.
        topic=data.get('topic',data.get('snapshot',{}).get('topic',{}))
        rec['title']=topic.get('title')
coverage={'recorded_at':datetime.now(UTC).isoformat(),'listing_retrieved_at':listing['retrieved_at'],
    'notebooks_date_run_count':len(listing['notebooks']['dateRun']),
    'notebooks_vote_count_count':len(listing['notebooks']['voteCount']),
    'notebooks_updated_since_2026_10_14_utc':sum(r['lastRunTime']>='2026-10-14' for r in listing['notebooks']['dateRun']),
    'topics_listed':len(listing['topics']), 'notebooks_downloaded':len([r for r in notebooks if r.get('path')]),
    'topics_archived':sum(r['returncode']==0 for r in discussions),
    'notebooks':notebooks,'topics':[{k:v for k,v in r.items() if k!='result'} for r in discussions],
    'downloaded_outputs':files,
    'limitations':['Listings are a dated snapshot, not a source review of all entries.',
      '18 notebook sources received focused static inspection; no downloaded cells were executed.',
      'Only two notebook output endpoints were downloaded; one yielded 3 JSON files, the other 2 CSV files, plus logs.',
      'Public source pull strips cell execution evidence; it is not evidence that the notebook did not execute.',
      'Kaggle output fetch used latest public ref, not a version-pinned URL; recorded hashes identify the retrieved bytes.',
      'Removed/unavailable discussion comments were not recovered. Public LB badges were not independently re-fetched.',
      'No raw competition data or private test data was newly analyzed; no experiment was created, run or submitted.']}
(HERE/'coverage.json').write_text(json.dumps(coverage,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({k:v for k,v in coverage.items() if isinstance(v,(str,int))},ensure_ascii=False,indent=2))
print(json.dumps(summary,ensure_ascii=False,indent=2))
