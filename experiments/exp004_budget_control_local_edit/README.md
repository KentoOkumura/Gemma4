# exp004_budget_control_local_edit

## 概要

- 目的: 探索制御・局所編集・修正済みの呼び出し形式の公開解決数を、保存済みexp001と比較する。現在は課題時間だけを短縮した際の生成時間と解決数を確認する段階で、比較条件の差は[結果](result.md)へ明記する。
- 差分: 単一skillの固定操作、探索終了と追加読解の制限、SEARCH/REPLACE編集。現在の呼び出しは`args.request`の単一文字列で操作を渡す。
- リスク: 必要情報の不足、意味的な誤修正、各変更の個別寄与を分離できないこと、公開課題への反復調整、既存exp001との生成環境の違い、初回中断を含む比較。
- 次: [7分設定の公式採点の時間制限超過](result.md#2026-11-02-7分設定の公式採点も時間制限超過)を踏まえ、時間予算を再変更するかをユーザーが判断する。実験の採否・完了は未判断。進捗は[現在の作業](SESSION_NOTES.md#現在の作業)を参照。

## 正の記録

- 数値・実験status・構造化された証拠: [metrics.json](metrics.json)
- 設定・系譜: [config.yaml](config.yaml)
- 契約・根拠・移行元の全文: [requirements.md](requirements.md)
- 解釈・ユーザー判断: [result.md](result.md)
- 実行中の時系列: [SESSION_NOTES.md](SESSION_NOTES.md)

## 実行入口

- 新構成: [inference.ipynb](exp004_budget_control_local_edit_inference.ipynb)
- exp001構成の追加対照の実行入口（過去実行）: [control.ipynb](exp004_budget_control_local_edit_control.ipynb)。現在の比較は元のexp001の保存済み結果を使う。
- 正のJupytext source: [inference.py](exp004_budget_control_local_edit_inference.py)。両Notebookの同期は[prepare_notebooks.py](prepare_notebooks.py)。
- ローカルZIP生成: [build_agents.py](build_agents.py)
- 公式提出用ZIPの保存: [submission.ipynb](exp004_budget_control_local_edit_submission.ipynb)。現在のconfigに固定した[7分の評価済みZIP](artifacts/submission_v3/evaluated_zip_audit.json)をCPUでそのまま出力する。
- 同一条件の比較: [compare_runs.py](compare_runs.py)。生成の設定・入力・環境・初回attempt・監査証拠を照合し、条件差がある比較を拒否する。
- 既存exp001との全課題比較: [compare_saved_exp001.py](../../studies/exp004_execution/compare_saved_exp001.py)。保存結果の来歴・課題対応と条件差を明示して集計する。

学習は行わない。最初のフル生成・採点はKaggleで実行する。
