"""Complete the authorized v2 dispatch only while Kaggle still has v1."""
import ast
import base64
import io
import json
import os
import re
import subprocess
import zipfile
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from kaggle.api.kaggle_api_extended import KaggleApi
import run_environment_repair as repair
from run_corpus_recovery_20261022 import ART, EXP, KIND, STATE, sha


with repair.execution.execution_lock(ART/'execution.lock'):
    state = json.loads(STATE.read_text())
    job = state['jobs'][KIND]
    assert state['transport_retry_authorization'].endswith('修正版v2を1回実行し、検証後にdata v5へ進める')
    assert job['phase'] == 'dispatching' and not job.get('version')
    api = KaggleApi(); api.authenticate()
    before = repair.remote_state(api, job['kernel'], 1)
    assert before['latest_version'] == 1 and before['status']['status'] == 'ERROR'
    assert sha(ART/'teacher_preparation_state.json') == state['previous_teacher_sha256']
    package = EXP/'kaggle'/KIND
    # Restore only the small URL catalog from the already prepared package.
    notebook = json.loads((package/job['metadata']['code_file']).read_text())
    catalog_path = ART/'private_transport/corpus_v4_output_urls.json.gz'
    for cell in notebook['cells']:
        source = ''.join(cell.get('source', []))
        if '_KAGGLE_SUPPORT_ZIP_B64 =' not in source:
            continue
        for node in ast.parse(source).body:
            if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == '_KAGGLE_SUPPORT_ZIP_B64' for t in node.targets):
                blob = base64.b64decode(ast.literal_eval(node.value))
                with zipfile.ZipFile(io.BytesIO(blob)) as archive:
                    catalog_path.write_bytes(archive.read('assets/corpus_v4_output_urls.json.gz'))
                catalog_path.chmod(0o600)
    assert sha(catalog_path) == state['transport_catalog']['sha256']
    hook = Path(__file__).resolve().parent/'capture_kaggle_http'
    error_path = ART/'corpus_v2_dispatch_http_error_20261022.json'
    env = {**os.environ, 'PYTHONPATH':str(hook), 'KAGGLE_DIAGNOSTIC_ERROR_FILE':str(error_path.resolve())}
    try:
        result = subprocess.run(['make','push-kaggle-notebook','EXP='+EXP.name,'NOTEBOOK='+KIND],env=env,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        (ART/'corpus_v2_dispatch_diagnostic_20261022.log').write_text(result.stdout)
        after = repair.remote_state(api, job['kernel'], 1 if result.returncode else 2)
        event = {'before':before,'after':after,'returncode':result.returncode,'at_jst':datetime.now(ZoneInfo('Asia/Tokyo')).isoformat()}
        state.setdefault('dispatch_observations', []).append(event)
        if result.returncode:
            repair.execution.save(STATE, state)
            print(error_path.read_text() if error_path.exists() else result.stdout[-1500:])
            raise SystemExit(result.returncode)
        match = re.search(r'Kernel version (\d+) successfully pushed', result.stdout)
        assert match and int(match[1]) == after['latest_version'] == 2
        job.update(phase='running',version=2,at_jst=event['at_jst'])
        state['retry_requires_user_approval'] = False
        repair.execution.save(STATE, state)
        repair.execution.event('notebook_started',kind=KIND,kernel=job['kernel'],version=2,metadata=job['metadata'])
        repair.execution.verify_remote_metadata(KIND,job['metadata'],2)
        repair.execution.record({'execution.corpus_recovery_20261022.phase':'verifying_partial_output','execution.stop_reason':None},status='running')
        print(json.dumps(event,ensure_ascii=False))
    finally:
        catalog_path.unlink(missing_ok=True)
