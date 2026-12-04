"""Record explicit approval for exactly one repaired retry of the first two groups."""
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

exp = Path(__file__).resolve().parents[2] / 'experiments/exp005_external_rebench_edit_sft'
sys.path.insert(0, str(exp))
import run_execution as execution

with execution.execution_lock(execution.ARTIFACTS / 'execution.lock'):
    path = execution.ARTIFACTS / 'teacher_preparation_state.json'
    state = json.loads(path.read_text())
    for kind in ('deps_merge_001', 'deps_merge_002'):
        job = state['jobs'][kind]
        assert job['phase'] == 'blocked' and job['version'] == 1
        job.update(phase='pending', authorized_retry_after_version=1,
                   authorization='User explicitly approved each repaired v2 once on 2026-10-20')
    execution.save(path, state)
    evidence_path = execution.ARTIFACTS / 'consolidation_cell_repair/evidence.json'
    evidence = json.loads(evidence_path.read_text())
    evidence.update(retry_authorized_at=datetime.now(UTC).isoformat(), authorized_retry_versions={'deps_merge_001':2, 'deps_merge_002':2}, validation={'check_exp':'passed', 'targeted_tests_passed':30, 'tests_deselected':108, 'all_notebook_code_ast_matches':31})
    execution.save(evidence_path, evidence)
    execution.record({'execution.consolidation_cell_repair': evidence,
                      'execution.teacher_preparation.validation': evidence['validation'],
                      'execution.teacher_preparation.recurring_monitor': 'PAUSED',
                      'execution.jobs.deps_merge_001.1.outcome': 'failed',
                      'execution.jobs.deps_merge_002.1.outcome': 'failed',
                      'execution.stop_reason': None})
    notes = exp / 'SESSION_NOTES.md'
    text = notes.read_text()
    entry = '''### 2026-10-20 統合Notebookのセル変換修正

- 09:01 JST、起動中の制御コード修正で3本目のpackageが古くなり、push前validatorでローカル制御が停止した。3本目はKaggle CLI pushに到達していないため、初回実行として再準備する。
- 最初のdeps_merge_001・002 v1はKaggleでCOMPLETEだったが、コピー開始ログだけで終了した。関数内のインデント付きJupytext Markdownセル区切りにより、コピーと検証処理が説明セルへ変換されていた。v1指定APIで公開出力がconfig.yamlとproject.ymlだけであることを確認した。元の128本の保存済み出力は変更していない。
- セル区切りを修正し、Pythonソース全体とNotebookの全codeセルを結合したASTが一致する検査を追加。単なる構文検査・Jupytext往復一致では実行コード脱落を検出できなかったため、両者の一致を生成時とテストで必須にした。全31本を再生成し、check-expと関連test-expの30件が通過した（108件は対象外）。
- ユーザーが「2本を修正版v2で各1回再実行する」と明示承認。初回v1を履歴として保持し、001・002だけv2を一度許可する。以後の失敗で追加pushを自動反復しない。残り29本は未起動であり初回実行として続行する。
- 正本: [修復証拠](artifacts/consolidation_cell_repair/evidence.json)、[v1指定出力照会](artifacts/consolidation_cell_repair/initial_outputs.json)、metricsのexecution.consolidation_cell_repair。定期監視はPAUSEDを維持する。

'''
    notes.write_text(text.replace('## コマンドログ\n\n', '## コマンドログ\n\n' + entry, 1))
print('Approved retries recorded; no remote jobs pushed by this script')
