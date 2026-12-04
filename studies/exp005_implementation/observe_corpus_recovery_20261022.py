"""Read exact-version state and bounded logs without touching controller state."""
import json
import argparse
import signal
from pathlib import Path
from kaggle.api.kaggle_api_extended import KaggleApi
from run_environment_repair import remote_state
ART = Path('experiments/exp005_external_rebench_edit_sft/artifacts')
api = KaggleApi(); api.authenticate()
kernel = 'kentookumura/exp005-corpus-v4-preserve'
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--version',type=int,default=2)
version = parser.parse_args().version
remote = remote_state(api, kernel, version)
assert remote['latest_version'] == version
records, count, tail = [], 0, []
def timeout(*_):
    raise TimeoutError()
signal.signal(signal.SIGALRM, timeout)
signal.alarm(20)
stop = 'stream_end'
try:
    for event in api.kernels_logs_stream(kernel):
        count += 1
        data = str(event.get('data', ''))
        tail = (tail + data.splitlines())[-12:]
        if 'corpus_' in data or 'Error' in data:
            records.append({k:v for k,v in event.items() if k in ('time','data','stream_name')})
except Exception as error:
    stop = type(error).__name__
finally:
    signal.alarm(0)
report = {'remote': remote, 'events': count, 'stop': stop, 'records': records, 'tail': tail}
(ART / f'corpus_recovery_v{version}_observation_20261022.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report,indent=2))
