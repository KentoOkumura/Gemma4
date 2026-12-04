import json
import re
import sys
from pathlib import Path

exp = Path(__file__).resolve().parents[2] / 'experiments/exp005_external_rebench_edit_sft'
sys.path.insert(0, str(exp))
import run_execution as execution

plan = json.loads((exp / 'artifacts/dependency_consolidation_plan.json').read_text())
current = '保存済み依存環境をKaggle CPUで統合し、全検証後に教師データ生成を開始する。定期監視はPAUSEDを維持する。'
notes = exp / 'SESSION_NOTES.md'
text = notes.read_text()
text = re.sub(r'## 現在の作業\n.*?(?=\n## )', '## 現在の作業\n\n- ' + current + '\n', text, count=1, flags=re.S)
entry = '''### 2026-10-20 教師データ生成への接続

- ユーザーの教師データ生成開始依頼を受領。最初にinspect_monitor.pyと実PIDを照合し、旧5workerのCOMPLETE・保存済み全5,219件、実行controller不在を確認。OSロック取得後に統合計画を作成した。
- 128本の保存manifestとreceiptを照合し、課題別receiptは5,219件で重複なし。約283 GBを容量上限内の31本へ統合する。元manifestと全ファイルのSHAをKaggleで照合し、元のcheckpoint一覧と課題の優先順を保持する。ローカルへ大きな出力は取得しない。
- data・inferenceの接続先は全31本の検証後に切り替え、入力数をpush前に再検査する。初回dataはNotebook31＋Dataset3＋Model2＋competition1の計37入力となる。終了済みworkerは再pushしない。
- private CPU・internet/GPU/TPU無効・固定Docker、最大5本の同時実行とする。GPU quotaは消費しない。新規の継続処理は統合からdataの初回起動までを担当し、学習を自動で開始しない。定期監視のPAUSEDは維持する。
- check-exp、strict validate-exp、統合Notebookのpackage生成を確認。test-expは変更範囲の統合・入力選択・controller再開・Dataset登録・停止記録を対象とした。詳細な件数はmetricsのexecution.teacher_preparation.validationを正とする。
- 実行計画とSHA: [統合計画](artifacts/dependency_consolidation_plan.json)。実行状況: [継続処理の状態](artifacts/teacher_preparation_state.json)。今回の統合は保存場所だけの変更であり、教師生成や学習の成果は未取得。

'''
text = text.replace('## コマンドログ\n\n', '## コマンドログ\n\n' + entry, 1)
text = re.sub(r'## 次のアクション\n.*', '## 次のアクション\n\n- [継続処理の状態](artifacts/teacher_preparation_state.json)で全統合出力の検証とdata初回起動を確認する。\n- 教師生成後はmanifest・採用課題・教師件数と除外理由を照合して学習へ接続する。実験の採否・完了はユーザー判断待ち。\n', text, flags=re.S)
notes.write_text(text)
readme = exp / 'README.md'
readme.write_text(re.sub(r'^- 次:.*$', '- 次: ' + current + ' [実行記録](SESSION_NOTES.md#次のアクション)を参照する。', readme.read_text(), flags=re.M))
execution.record({'execution.teacher_preparation': {'plan_sha256': plan['plan_sha256'], 'source_parts': 128, 'groups': 31, 'processed_issues': 5219, 'validation': {'check_exp': 'passed', 'validate_exp': 'passed', 'targeted_tests_passed': 28, 'tests_deselected': 108}, 'recurring_monitor': 'PAUSED', 'scope': 'consolidate_then_start_data_only'}})
