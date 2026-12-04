"""Freeze the v4 evidence and authorized operational repair before editing code."""
import hashlib
import json
import shutil
import sys
from pathlib import Path

EXP = Path(__file__).resolve().parents[2] / 'experiments/exp005_external_rebench_edit_sft'
sys.path.insert(0, str(EXP))
import run_execution as execution

with execution.execution_lock(execution.ARTIFACTS / 'execution.lock'):
    out = execution.ARTIFACTS / 'data_v4_before_recovery_20261022'
    assert not out.exists(), 'Snapshot already exists; do not overwrite'
    out.mkdir()
    names = ['config.yaml', 'data_pipeline.py', 'environment.py', 'environment_repair.py',
             EXP.name + '_data.py', EXP.name + '_data.ipynb', 'requirements.md']
    for name in names:
        shutil.copy2(EXP / name, out / name)
    assert hashlib.sha256((out / (EXP.name + '_data.py')).read_bytes()).hexdigest() == '46507eeec141f526fb2e332ff5149697e400fe5df454b533873b287052ad3376'
    rows = []
    for line in (execution.ARTIFACTS / 'kaggle_data_v4_end_20261022.log').read_text().splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict) and row.get('stage') == 'task_result':
            rows.append(row)
    assert len(rows) == 575 and len({r['instance_id'] for r in rows}) == 575
    assert [r['completed'] for r in rows] == list(range(1, 576))
    plan = {
        'authorization': '2026-10-22 user: これで続けてください (期限管理・Sphinx入力修復・途中成果検証後に再開)',
        'source_kernel': 'kentookumura/exp005-external-rebench-edit-sft-data', 'source_version': 4,
        'expected_issues': 5219, 'revision': execution.config()['external_data']['revision'],
        'contract': {'input': '5b234d6f5bc2c91f4f631bfa959212438855915fbb505afc616e50dcf27e49ea',
                     'config': '149e0d74f9fd5ad9a30ebbaa23273848633ae0ccf35ea2363086be0f4e8e80a2',
                     'source': '46507eeec141f526fb2e332ff5149697e400fe5df454b533873b287052ad3376'},
        'observed_results': rows,
        'rerun_reasons': {'tox-dev__sphinx-autodoc-typehints-474': 'test_runtime_input_path_escapes'},
        'maximum_bytes': 10 * 1024**3, 'reserve_bytes': 5 * 1024**3,
    }
    execution.save(out / 'recovery_plan.json', plan)
    execution.save(out / 'protected_sha256.json', {
        name: hashlib.sha256((execution.ARTIFACTS / name).read_bytes()).hexdigest()
        for name in ('teacher_preparation_state.json', 'dependency_parallel_state.json',
                     'environment_repair_run_20261020.json', 'environment_compatibility_run_20261020.json')
    })
    path = EXP / 'requirements.md'
    path.write_text(path.read_text() + '''\n\n## 2026-10-22 承認: data v4の期限修復と途中成果の再利用\n\n- ユーザー「これで続けてください」により、期限管理・Sphinxの索引入力接続を修正し、途中成果を検証してから再開する。保存用CPU Notebook初回1回、検証後のdata v5を1回に限定する。定期監視はPAUSEDを維持する。\n- 開始時刻は最初のコードセルで取得し、入力準備も12時間上限に含める。既存の課題開始前の残時間判定に加え、保存余裕を残した絶対期限で未完了課題を中断する。期限による中断は課題の不合格・処理済みとして封印しない。既存の課題別install/test上限、分割、全テスト、教師生成条件は変更しない。\n- Sphinxの索引2ファイルは、検証済みreceiptに記載されたSHAと実体を確認して一時入力へコピーする。範囲外パスの拒否は維持する。修復前の準備計画・Kaggle出力は変更しない。\n- v4のソース・設定・入力のハッシュと575件の結果ログを固定する。Kaggle内で各課題の契約・全checkpoint記載ファイル・audit・教師例を照合し、未封印の576件目以降は再利用しない。Sphinxの失敗記録は履歴へ保持し、再利用する574件から除外して再処理する。コピー先の全ファイルも再検証し、manifestと検証receiptを公開する。\n- 新旧ソースの相違は期限・入力接続・保存済み成果の検証だけに限定する。引き継ぎは固定された保存manifest、元の課題契約、現行入力・課題・再開先ソース・設定の照合をすべて通る場合だけ許可し、旧checkpointを書き換えない。教師例の重複加算を防ぎ、元の不合格も分母に残す。\n- 合成入力で欠損・改変・異なる契約・パス逸脱・未完了課題・期限中断・Sphinx接続を検査し、check-exp/test-exp/validate-expを通す。実ファイルの全検証と教師生成はKaggleのみ。学習・submission・実験採否判断はこの作業では行わない。\n''')
    print(out)
