"""Finish this one authorized preservation-to-data chain, then exit; never retry jobs."""
import argparse
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from kaggle.api.kaggle_api_extended import KaggleApi
import run_environment_repair as repair
from run_corpus_recovery_20261022 import ART, EXP, KIND, STATE, sha

CONTROL = ART/'corpus_to_data_v5_continuation.json'
LOCK = ART/'corpus_to_data_v5_continuation.lock'
LOG = ART/'corpus_to_data_v5_continuation.log'


def now():
    return datetime.now(ZoneInfo('Asia/Tokyo')).isoformat()


def persist(value, **updates):
    value.update(at_jst=now(), **updates)
    repair.execution.save(CONTROL,value)


def current_documents(message, next_action):
    evidence = '[継続処理](artifacts/corpus_to_data_v5_continuation.json)・[保存検証](artifacts/corpus_recovery_run_20261022.json)'
    path = EXP/'README.md'
    path.write_text(re.sub(r'^- 次:.*$', '- 次: '+message+' '+evidence+'。',path.read_text(),count=1,flags=re.M))
    path = EXP/'SESSION_NOTES.md'
    text = re.sub(r'(## 現在の作業\n).*?(?=\n## )',r'\1\n- '+message+' '+evidence+'。\n',path.read_text(),count=1,flags=re.S)
    text = re.sub(r'(## 次のアクション\n).*?(?=\n## |\Z)',r'\1\n'+next_action+' '+evidence+'。\n',text,count=1,flags=re.S)
    text = text.replace('## コマンドログ\n\n','## コマンドログ\n\n- '+now()+' '+message+' '+evidence+'。\n\n',1)
    path.write_text(text)
    path = EXP/'result.md'
    text = re.sub(r'(## 次\n).*?(?=\n## |\Z)',r'\1\n'+next_action+' '+evidence+'。定期監視はPAUSED。\n',path.read_text(),count=1,flags=re.S)
    text = text.replace('## 実行証拠\n','## 実行証拠\n\n- '+now()+' '+message+' '+evidence+'。\n',1)
    path.write_text(text)


def execute():
    with repair.execution.execution_lock(LOCK):
        state = json.loads(STATE.read_text()); job = state['jobs'][KIND]
        assert job['version'] == 2 and job['phase'] == 'running'
        assert not state.get('data_retry_authorized'), 'Already advanced; inspect instead of repeating'
        assert state['catalog_dataset']['private'] and state['catalog_dataset']['ready']
        assert sha(ART/'teacher_preparation_state.json') == state['previous_teacher_sha256']
        tests = ART/'corpus_catalog_tests_20261022.log'
        assert re.search(r'^298 passed in',tests.read_text(),re.M)
        assert 'All checks passed!' in (ART/'corpus_catalog_check_20261022.log').read_text()
        assert 'experiment validation passed (strict)' in (ART/'corpus_catalog_validate_20261022.log').read_text()
        assert json.loads((ART/'data_v5_package_size_20261022.json').read_text())['serialized_bytes'] < 1_000_000
        value = {'process_id':os.getpid(),'started_at_jst':now(),'phase':'waiting_for_preservation_v2',
                 'kernel':job['kernel'],'version':2,'lock':str(LOCK),'recurring_automation':'PAUSED',
                 'allowed_next_data_version':5,'additional_preservation_pushes':0,'resume_calls':0}
        persist(value)
        repair.execution.record({'execution.runner':{'process_id':os.getpid(),'state':value['phase'],
            'entrypoint':Path(__file__).name,'lock':str(LOCK),'heartbeat':str(CONTROL)},
            'execution.corpus_recovery_continuation':str(CONTROL)},status='running')
        current_documents('保存用v2で途中成果を取得・検証中。指定private Datasetの全内容SHAと298件のテストを確認済み。全ファイル検証成功後にdata v5を1回開始する継続処理を起動。定期監視はPAUSED',
                          '保存用v2の全ファイルと公開manifestを照合してからdata v5を1回開始する。v2失敗時は追加pushせず原因を確認する')
        api = KaggleApi(); api.authenticate()
        failures = 0
        deadline = time.monotonic() + repair.execution.config()['runtime']['notebook_time_limit_hours'] * 3600
        try:
            while time.monotonic() < deadline:
                try:
                    remote = repair.remote_state(api,job['kernel'],2)
                except Exception as error:
                    failures += 1
                    persist(value,consecutive_api_errors=failures,last_api_error=type(error).__name__)
                    if failures >= 5:
                        raise RuntimeError('Repeated status API errors; computation state is unconfirmed') from None
                    time.sleep(45); continue
                failures = 0
                assert remote['latest_version'] == 2, 'Unexpected newer version; do not mix outputs'
                persist(value,remote=remote,consecutive_api_errors=0)
                status = remote['status']['status']
                if status == 'COMPLETE':
                    persist(value,phase='verifying_before_data_v5',resume_calls=1)
                    subprocess.run(['uv','run','python',str(Path(__file__).with_name('run_corpus_recovery_20261022.py')),'resume'],
                                   cwd=repair.execution.ROOT,env=repair.execution.ENV,check=True)
                    for _ in range(24):
                        teacher = json.loads((ART/'teacher_preparation_state.json').read_text())
                        if teacher['data'].get('version') == 5 and teacher['data']['phase'] == 'running':
                            remote_data = repair.remote_state(api,teacher['data']['metadata']['id'],5)
                            assert remote_data['latest_version'] == 5
                            persist(value,phase='data_v5_started_controller_finished',data=teacher['data'],data_remote=remote_data)
                            repair.execution.record({'execution.corpus_recovery_continuation_result':value},status='running')
                            current_documents('保存用v2の全ファイル・manifest検証が成立し、574課題・267教師例を保持してdata v5を1回開始。Sphinxの旧失敗は履歴へ分けて再処理する。単発の継続処理は終了、定期監視PAUSED',
                                              'data v5で途中成果の再検証とSphinx再処理、新しい教師生成のログを確認する。学習・比較・実験の採否は未実施')
                            return
                        if teacher['data']['phase'] in {'failed','blocked'}:
                            raise RuntimeError('Data v5 dispatch blocked; no automatic retry')
                        time.sleep(5)
                    raise RuntimeError('Data dispatch did not settle; inspect existing process, never repeat push')
                if status not in {'RUNNING','QUEUED','PENDING'}:
                    raise RuntimeError('Preservation v2 ended with '+status+'; no extra retry authorized')
                time.sleep(45)
            raise RuntimeError('Continuation observation window ended; no notebook was cancelled')
        except Exception as error:
            persist(value,phase='blocked',error=str(error)[:1200])
            repair.execution.record({'execution.corpus_recovery_continuation_result':value,'execution.runner.state':'stopped',
                                     'execution.stop_reason':str(error)[:1200]},status='failed')
            current_documents('保存用v2からdata v5への継続処理が保留。詳細は継続処理のerrorを参照。元出力を保持し、追加pushなし。定期監視PAUSED',
                              '保存用v2の対象versionと失敗証拠を確認する。未承認の再pushは行わない')
            raise


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--detach',action='store_true')
    args = parser.parse_args()
    if args.detach:
        with LOG.open('a') as stream:
            child = subprocess.Popen(['uv','run','python',str(Path(__file__).resolve())],cwd=repair.execution.ROOT,
                env=repair.execution.ENV,stdin=subprocess.DEVNULL,stdout=stream,stderr=subprocess.STDOUT,start_new_session=True)
        print(json.dumps({'launcher_pid':child.pid,'state':str(CONTROL),'log':str(LOG)}))
    else:
        execute()
