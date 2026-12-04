"""Verify preservation receipt and observe only data v5's startup, without downloads of corpus data."""
import json
import signal
from datetime import datetime
from zoneinfo import ZoneInfo

from kaggle.api.kaggle_api_extended import KaggleApi
import run_environment_repair as repair
from run_corpus_recovery_20261022 import ART, STATE, sha

api = KaggleApi(); api.authenticate()
state = json.loads(STATE.read_text())
job = state['jobs']['corpus_recover']
assert job['phase'] == 'verified' and job['version'] == 2
saved = repair.remote_state(api,job['kernel'],2)
assert saved['latest_version'] == 2 and saved['status']['status'] == 'COMPLETE'
proof, proof_sha = repair.fetch_json(api,job['kernel'],2,'artifacts/corpus_recovery/verification.json',ART/'corpus_recovery_v2')
manifest_path = ART/'corpus_recovery_v2/artifacts/corpus_recovery/input_manifest.json'
assert proof_sha == job['verification_sha256']
assert sha(manifest_path) == proof['manifest_sha256'] == job['manifest_sha256']
manifest = json.loads(manifest_path.read_text())
assert proof['all_files_verified'] and proof['verified_files'] == len(manifest['files']) == 6633
assert proof['verified_issues'] == 575 and proof['retained_issues'] == 574 and proof['teacher_examples'] == 267
assert manifest['archived_tasks'] == ['tox-dev__sphinx-autodoc-typehints-474']
teacher = json.loads((ART/'teacher_preparation_state.json').read_text())
assert len(teacher['jobs']) == 31 and all(j['phase'] == 'verified' for j in teacher['jobs'].values())
assert teacher['data']['version'] == 5
kernel = teacher['data']['metadata']['id']
remote = repair.remote_state(api,kernel,5)
assert remote['latest_version'] == 5
events,records,tail = 0,[],[]
def timeout(*_):
    raise TimeoutError()
signal.signal(signal.SIGALRM,timeout); signal.alarm(25)
stop = 'stream_end'
try:
    for event in api.kernels_logs_stream(kernel):
        events += 1
        data = str(event.get('data',''))
        tail = (tail+data.splitlines())[-10:]
        if any(token in data for token in ('"stage":','"split_counts":','task_result','Error','Traceback')):
            records.append({k:v for k,v in event.items() if k in ('time','data','stream_name')})
except Exception as error:
    stop = type(error).__name__
finally:
    signal.alarm(0)
report = {'at_jst':datetime.now(ZoneInfo('Asia/Tokyo')).isoformat(),'preservation':saved,
          'proof':proof,'proof_sha256':proof_sha,'data':remote,'events':events,'log_stop':stop,'records':records,'tail':tail,
          'previous_31_groups_unchanged':True,'recurring_automation':'PAUSED'}
repair.execution.save(ART/'data_v5_start_observation_20261022.json',report)
print(json.dumps(report,ensure_ascii=False,indent=2))
