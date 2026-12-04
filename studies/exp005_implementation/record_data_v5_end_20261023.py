"""Record normal partial-corpus completion, keeping further dispatch unapproved."""
import json
import re
from copy import deepcopy
from pathlib import Path

import run_environment_repair as repair

EXP, ART = repair.EXP, repair.execution.ARTIFACTS
assessment_path = ART / 'data_v5_end_assessment_20261023.json'
report = json.loads(assessment_path.read_text())
assert report['version'] == 5 and report['remote_status'] == 'COMPLETE'
assert report['outcome'] == 'partial_corpus_saved' and not report['execution_finished']
assert not report['additional_push_performed']
assert not any(report['local_processes']['locks'].values())
with repair.execution.execution_lock(ART / 'execution.lock'):
    state_path = ART / 'teacher_preparation_state.json'
    before = json.loads(state_path.read_text())
    assert before['data']['version'] == 5 and before['data']['phase'] == 'running'
    state = deepcopy(before)
    state.update(phase='partial_corpus_saved', at=report['at_jst'])
    state['data'].update(phase='complete', remote_status='COMPLETE', outcome='partial_corpus_saved',
                         corpus_execution_finished=False, processed_issues=908, expected_issues=5219,
                         remaining_issues=4311, assessment=str(assessment_path),
                         next_version_authorized=False)
    assert state['jobs'] == before['jobs']
    repair.execution.save(state_path, state)
    execution_state = json.loads((ART / 'execution_state.json').read_text())
    execution_state.update(at=report['at_jst'], stage='partial_corpus_saved', kind='data',
                           kernel=report['kernel'], version=5, remote_status='COMPLETE',
                           process_alive=False, corpus_execution_finished=False,
                           assessment=str(assessment_path))
    repair.execution.save(ART / 'execution_state.json', execution_state)
    progress = {k: report[k] for k in (
        'at_jst', 'version', 'remote_status', 'processed_issues', 'expected_issues', 'remaining_issues',
        'inherited_issues', 'newly_processed_issues', 'teacher_examples', 'inherited_teacher_examples',
        'new_teacher_examples', 'environment_verified', 'execution_finished', 'manifest_sha256',
    )}
    progress.update(evidence=str(assessment_path), compute_progress_confirmed=True,
                    currently_running=False, outcome='partial_corpus_saved')
    repair.execution.record({
        'execution.stage': 'partial_corpus_saved',
        'execution.jobs.data.5.outcome': 'complete',
        'execution.jobs.data.5.remote_status': 'COMPLETE',
        'execution.jobs.data.5.corpus_execution_finished': False,
        'execution.jobs.data.5.assessment': str(assessment_path),
        'execution.jobs.data.5.corpus_manifest_sha256': report['manifest_sha256'],
        'execution.teacher_preparation.phase': state['phase'],
        'execution.teacher_preparation.data': state['data'],
        'execution.data_preparation_progress': progress,
        'execution.data_v5_end_20261023': {k: v for k, v in report.items() if k != 'local_processes'},
        'execution.stop_reason': None,
    })
    evidence = '[data v5の完了照合](artifacts/data_v5_end_assessment_20261023.json)'
    current = 'data v5は時間上限前に途中保存し正常終了。全件の教師生成は未完了。期限管理とSphinx入力修復は実課題で成立。次versionの起動前に保存出力の再検証と再開入力の準備が必要。定期監視はPAUSED。' + evidence + '。'
    next_action = 'v5の保存出力をKaggle側で全ファイル再検証し、課題ごとの新旧契約を保った継続入力を準備する。今回の承認はdata v5の1回までなので、追加pushは新たな実行承認後。学習は全件教師生成後。' + evidence + '。'
    path = EXP / 'README.md'
    path.write_text(re.sub(r'^- 次:.*$', '- 次: ' + current, path.read_text(), count=1, flags=re.M))
    path = EXP / 'SESSION_NOTES.md'
    text = re.sub(r'(## 現在の作業\n).*?(?=\n## )', r'\1\n- ' + current + '\n', path.read_text(), count=1, flags=re.S)
    entry = (
        '### ' + report['at_jst'] + ': data v5の正常終了と途中保存\n\n'
        '- v5指定APIでCOMPLETE、公開manifestでexecution_finished=falseを確認。ログの36,479秒時点で残時間判定による途中保存へ進み、最終ログは36,511.7秒。Kaggleの強制タイムアウトではない。\n'
        '- 574課題・267教師例の再検証と復元が実行ログにあり、新規334課題・180教師例を追加。累計908/5,219課題、教師447例（train 440、dev 7）、環境検証通過111課題。未処理4,311課題。旧574と新334のID集合は重複せず、908 checkpointの一覧と一致。引き継ぎ分を二重加算していない。\n'
        '- Sphinxの修復対象は、修正前の必須テスト失敗、正解適用後と教師編集後の必須83テスト成功を確認。教師3例を生成し、checkpoint・audit・教師例のSHAをmanifestと照合した。\n'
        '- v5のmanifestは10,518ファイルを宣言し、引き継いだ6,619ファイルのSHA宣言は保存用v2と一致。diagnosticsと小さな選択checkpoint、Sphinxのaudit・教師例を取得して照合。全出力ファイルの公開後再検証はまだ行っていない。大きいsplit本文・Pandas auditは2 MB上限で取得を打ち切り、元splitのSHA一致と小さいcheckpointだけ確認した。\n'
        '- 起動用PID 22634と単発継続PID 18434は不在、OSロックは解放済み。既に正常終了した単発起動処理に一致。31統合入力を維持してdata状態を途中保存済みへ更新。追加push・学習・定期監視再開は行っていない。\n'
        '- 証拠: ' + evidence + '。\n\n'
    )
    text = text.replace('## コマンドログ\n\n', '## コマンドログ\n\n' + entry, 1)
    text = re.sub(r'(## 次のアクション\n).*?(?=\n## |\Z)', r'\1\n' + next_action + '\n', text, count=1, flags=re.S)
    path.write_text(text)
    path = EXP / 'result.md'
    text = re.sub(r'(## 次\n).*?(?=\n## |\Z)', r'\1\n' + next_action + ' 定期監視はPAUSED。\n', path.read_text(), count=1, flags=re.S)
    text = text.replace('## 実行証拠\n', '## 実行証拠\n\n- ' + report['at_jst'] + ' data v5は期限前に途中保存し正常終了した。Sphinxの入力修復と既存教師の復元が成立し、教師例が増えた。全課題の教師生成・学習・モデル比較は未完了であり、修復成立を学習効果の確認とは扱わない。' + evidence + '。\n', 1)
    path.write_text(text)
print(json.dumps({'assessment': str(assessment_path), 'state': state['phase'], 'additional_push_performed': False}))
