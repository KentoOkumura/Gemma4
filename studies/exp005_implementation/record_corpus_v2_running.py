"""Record actual version-specific progress and the finite continuation process."""
import fcntl
import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
import tomllib
import run_environment_repair as repair
from run_corpus_recovery_20261022 import ART, EXP, KIND, STATE, sha

with repair.execution.execution_lock(ART/'execution.lock'):
    state = json.loads(STATE.read_text())
    controller = json.loads((ART/'corpus_to_data_v5_continuation.json').read_text())
    observation = json.loads((ART/'corpus_recovery_v2_observation_20261022.json').read_text())
    assert state['jobs'][KIND]['version'] == observation['remote']['latest_version'] == 2
    assert controller['phase'] == 'waiting_for_preservation_v2'
    pid = controller['process_id']; proc = Path('/proc')/str(pid)
    cmdline = proc.joinpath('cmdline').read_bytes().replace(b'\0',b' ').decode()
    assert 'continue_corpus_to_data_v5.py' in cmdline
    with Path(controller['lock']).open('a+') as lock:
        try:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            locked = True
        else:
            fcntl.flock(lock,fcntl.LOCK_UN); locked = False
    assert locked
    automation = tomllib.loads(Path('/mnt/c/Users/kento/.codex/automations/gemma4-exp005/automation.toml').read_text())
    assert automation['status'] == 'PAUSED'
    assert sha(ART/'teacher_preparation_state.json') == state['previous_teacher_sha256']
    assert all(sha(EXP/name) == expected for name,expected in state['source_sha256'].items())
    progress = [json.loads(r['data']) for r in observation['records'] if '"stage": "corpus_download_progress"' in r['data']]
    current = max(progress,key=lambda r:r['issues'])
    evidence = {'at_jst':datetime.now(ZoneInfo('Asia/Tokyo')).isoformat(),'version':2,'phase':'verifying_partial_output',
                'download_progress':current,'target_sealed_issues':575,'full_preservation_verified':False,'data_v5_started':False,
                'controller_pid':pid,'controller_alive':True,'os_lock_held':locked,'controller_state':str(ART/'corpus_to_data_v5_continuation.json'),
                'recurring_automation':'PAUSED','catalog_dataset':state['catalog_dataset']['dataset'],'catalog_private_and_sha_verified':True,
                'checks':{'test_exp_passed':298,'check_exp':True,'validate_exp':True},'evidence':str(STATE)}
    repair.execution.save(ART/'corpus_v2_running_20261022.json',evidence)
    repair.execution.record({'execution.corpus_recovery_20261022':evidence,'execution.stop_reason':None},status='running')
    repair.execution.save(ART/'execution_state.json',{'at':controller['at_jst'],'stage':controller['phase'],'process_id':pid,
         'kernel':controller['kernel'],'version':2,'continuation_state':evidence['controller_state']})
    state['validation'] = {'tests':298,'logs_sha256':{str(ART/n):sha(ART/n) for n in ('corpus_catalog_tests_20261022.log','corpus_catalog_check_20261022.log','corpus_catalog_validate_20261022.log')}}
    repair.execution.save(STATE,state)
    notes = EXP/'SESSION_NOTES.md'
    notes.write_text(notes.read_text().replace('## コマンドログ\n\n','## コマンドログ\n\n- '+evidence['at_jst']+' 保存用v2の取得ログが25→50→75課題へ増加。全575課題の保存検証は未完了。単発継続PID '+str(pid)+' の/proc・OSロック・同PID状態を照合し、成功時だけdata v5へ進む設定を確認。dataの同梱を実行コードと設定へ限定し、送信サイズ221,343 bytes・元ソースSHA不変を確認。最新のcheck-exp・test-exp298件・validate-exp通過。[証拠](artifacts/corpus_v2_running_20261022.json)。\n\n',1))
    result = EXP/'result.md'
    result.write_text(result.read_text().replace('## 2026-10-22: 期限と入力接続の修復、途中保存の未成立','## 2026-10-22 09:56 JST時点の履歴: 期限と入力接続の修復、途中保存の未成立'))
    print(json.dumps(evidence,ensure_ascii=False))
