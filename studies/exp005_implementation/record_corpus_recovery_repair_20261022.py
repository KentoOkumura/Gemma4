"""Record repairs and the exact failed preservation version; keep retry blocked."""
import ast
import json
import re
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
import run_environment_repair as repair
from run_corpus_recovery_20261022 import sha, STATE

EXP, ART = repair.EXP, repair.execution.ARTIFACTS
with repair.execution.execution_lock(ART/'execution.lock'):
    state = json.loads(STATE.read_text())
    job = state['jobs']['corpus_recover']
    assert job['phase']=='blocked' and job['version']==1
    teacher = json.loads((ART/'teacher_preparation_state.json').read_text())
    assert teacher['data']['version']==4 and teacher['data']['phase']=='blocked'
    assert len(teacher['jobs'])==31 and all(j['phase']=='verified' for j in teacher['jobs'].values())
    assert sha(ART/'teacher_preparation_state.json') == state['previous_teacher_sha256']
    checks = ART/'corpus_transport_check_20261022.log'
    tests = ART/'corpus_transport_tests_20261022.log'
    validate = ART/'corpus_transport_validate_20261022.log'
    assert 'All checks passed!' in checks.read_text() and 'already formatted' in checks.read_text()
    assert re.search(r'^286 passed in',tests.read_text(),re.MULTILINE)
    assert 'experiment validation passed (strict)' in validate.read_text()
    for path in (Path('studies/exp005_implementation/run_corpus_recovery_20261022.py'),Path('studies/exp005_implementation/retry_corpus_transport_20261022.py')):
        ast.parse(path.read_text())
    metadata = json.loads((ART/'kaggle_metadata/corpus_recover-v1/kernel-metadata.json').read_text())
    assert metadata['kernel_sources']==[]
    evidence = {'at_jst':datetime.now(ZoneInfo('Asia/Tokyo')).isoformat(),
        'authorization':'User 2026-10-22: これで続けてください',
        'repairs':['deadline includes input preparation; absolute task interruption before save margin',
                   'copy verified Sphinx inventories into the view; retain containment and SHA checks',
                   'verify and retain original sealed task contracts; rerun Sphinx and unsealed work'],
        'preservation_v1':{'kernel':job['kernel'],'version':1,'status':'ERROR','reason':job['reason'],
            'metadata':metadata,'observation':str(ART/'corpus_recovery_observation_20261022.json')},
        'partial_outputs_fully_verified':False, 'planned_retained_issues':574, 'planned_rerun_sphinx':1,
        'source_version_preserved':4, 'data_v5_started':False,
        'transport_fix':{'prepared':True,'proposed_version':2,'internet_required_for_output_retrieval':True,
                         'probe':str(ART/'corpus_transport_probe_20261022.json'),'account_credentials_in_notebook':False},
        'validation':{'passed_tests':286,'logs_sha256':{str(p):sha(p) for p in (checks,tests,validate)}},
        'source_sha256':{n:sha(EXP/n) for n in ('corpus_recovery.py','corpus_transport.py','data_deadline.py',
            'data_pipeline.py','environment.py','environment_repair.py',EXP.name+'_data.py',EXP.name+'_corpus_recover.py')},
        'recurring_monitor':'PAUSED','retry_requires_user_approval':True,'verified_consolidation_groups':31}
    target=ART/'corpus_recovery_repair_20261022.json'; repair.execution.save(target,evidence)
    repair.execution.save(ART/'execution_state.json',{'at':evidence['at_jst'],'stage':'awaiting_corpus_recovery_retry_approval',
        'kind':'corpus_recover','version':1,'remote_status':'ERROR','process_alive':False,'evidence':str(target)})
    repair.execution.record({'execution.corpus_recovery_20261022':{'phase':'awaiting_retry_approval','evidence':str(target),
        'preservation_version':1,'partial_outputs_fully_verified':False,'passed_tests':286},
        'execution.runner.state':'awaiting_corpus_recovery_retry_approval','execution.runner.process_alive':False,
        'execution.stop_reason':job['reason']},status='failed')
    readme=EXP/'README.md'
    readme.write_text(re.sub(r'^- 次:.*$', '- 次: 期限管理・Sphinx索引接続は修正済み。保存用v1はKaggle側でv4入力が接続されず失敗。直接取得方式の修正版v2を準備し、1回の再実行承認待ち。data v5は未開始。[修復と失敗記録](artifacts/corpus_recovery_repair_20261022.json)。',readme.read_text(),count=1,flags=re.MULTILINE))
    notes=EXP/'SESSION_NOTES.md'; text=notes.read_text()
    current='- 期限管理・Sphinx索引接続・途中成果の検証コードを修正。保存用v1は入力接続がKaggle側で空になりコピー前に失敗。取得URLでKaggle内へ直接取り込むv2を準備し、追加実行の承認待ち。data v4の元出力と31統合jobを保持。data v5は未開始、定期監視PAUSED。[記録](artifacts/corpus_recovery_repair_20261022.json)。'
    text=re.sub(r'(?<=## 現在の作業\n\n).*?(?=\n## )',current+'\n',text,count=1,flags=re.DOTALL)
    text=text.replace('## コマンドログ\n\n','## コマンドログ\n\n### '+evidence['at_jst']+' 期限・Sphinx入力修復と保存用v1の失敗\n\n- 最初の実行コードから期限を測り、入力準備を含める。絶対期限で中断した課題は処理済みに封印せず、後方の保存済み課題も先に全件読み込む。Sphinx索引を実体コピーして従来の範囲検査・SHA照合を維持。\n- 278件のテストとcheck-exp/validate-expを通過後、09:47 JSTに保存用v1を1回push。送信前のCPU機種継承ミスはローカルで修正済み。Kaggle metadataのkernel_sourcesが空で、split_manifest不在のためコピー開始前にERROR。元v4は変更していない。\n- v4指定APIが返す取得URLで小さなcheckpoint1件のHTTP 200・元契約を確認。アカウント認証をNotebookへ渡さず、Kaggle内で必要ファイルだけ取得する修正版を準備。欠損・改変・version違い・パス逸脱・サイズ超過・HTTP失敗を含む286件のtest-exp、check-exp、validate-exp通過。\n- 全575課題の実ファイル検証は未成立。574課題・267教師例の引き継ぎはまだ予定であり、data v5は開始していない。以前の同一対象追加retry制限に従い、保存用v2の1回の実行を確認する。\n- 証拠: [修復と失敗記録](artifacts/corpus_recovery_repair_20261022.json)。\n\n',1)
    text=re.sub(r'(?<=## 次のアクション\n\n).*?(?=\n## |\Z)', '- 保存用Notebookを修正版v2で1回実行する承認を確認する。全ファイル検証と公開manifest照合後に限り、既承認のdata v5を1回再開する。現時点の状態は[修復記録](artifacts/corpus_recovery_repair_20261022.json)を参照。\n',text,count=1,flags=re.DOTALL)
    notes.write_text(text)
    result=EXP/'result.md'; result.write_text(result.read_text()+'''\n\n## 2026-10-22: 期限と入力接続の修復、途中保存の未成立\n\n期限管理とSphinx索引の接続を修正し、286件の回帰テストを通過した。保存用v1は元data v4がKaggle入力へ接続されず、コピー前に失敗。v4出力APIからの直接取得方式を準備したが、全575課題の内容検証とdata v5再開は未実施。旧教師例267件はログ上の件数のままで、検証済み教師数に昇格しない。保存用v2の追加実行承認待ち。実験効果・採否は未判断。[実行証拠](artifacts/corpus_recovery_repair_20261022.json)。\n''')
    print(json.dumps({'evidence':str(target),'passed_tests':286,'data_v5_started':False,'retry_approval_required':True}))
