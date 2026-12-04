# exp005_external_rebench_edit_sft

## 概要

SWE-rebench V2のPython課題から実行可能な編集操作を作り、Gemma 4 31Bへ追加学習する。親の探索・編集・検証手順を保ち、adapterの有無で課題の解決数を比較する。

- 差分: 外部データの編集操作だけを予測するLoRAを追加する。
- リスク: 解決数低下の原因別の寄与は未確定。[全件比較と v13 の採否](result.md#ユーザー判断)
- 次: 学習なしの外部対照を次候補の比較に使う。[現在の判断と次の作業](result.md#次)

## 正の記録

- 要件と引き継いだ判断履歴: [requirements.md](requirements.md)
- 設定と系譜: [config.yaml](config.yaml)
- 数値・実験status・構造化された証拠: [metrics.json](metrics.json)
- 証拠の解釈とユーザー判断: [result.md](result.md)
- 実行記録: [SESSION_NOTES.md](SESSION_NOTES.md)

## 実行入口

- 教師の再構築はKaggleで完了。検証済み出力と実行証拠は [教師2,148例の再構築・全件検証](artifacts/corpus_repair_20261102/assessment.json) を参照する。旧入力を前提にした過去の起動処理は再実行しない。
- 2026-10-30のHydrus教師生成v1は終了済み。全ファイル検証の現在状態は[Hydrus教師生成と保存検証](artifacts/hydrus_final_assessment_20261030.json)を参照する。状態確認は[検証の状態確認](../../studies/exp005_implementation/run_audits_20261026.py)へ`corpus_verify_hydrus`を渡し、`--launch`は再実行しない。
- 2026-10-29に起動した新4本は[継続実行の状態確認](../../studies/exp005_implementation/run_remaining_20261029.py)へ`observe`を渡す。割当は[計画](artifacts/teacher_remaining_plan_20261029.json)、送信と観測の証拠は[実行記録](artifacts/teacher_remaining_run_20261029.json)を参照する。初回の送信は完了しているため`launch`を再実行しない。
- 全ファイル検証は[検証の状態確認](../../studies/exp005_implementation/run_audits_20261026.py)へ`corpus_verify_round7`、Hydrus診断は[修正版の状態確認](../../studies/exp005_implementation/run_hydrus_repair_20261029.py)へ`observe`を渡す。どちらも送信済みのversionを確認し、launchを再実行しない。
- 2026-10-26の4本は[当時の起動処理](../../studies/exp005_implementation/run_remaining_20261026.py)と[割当計画](artifacts/teacher_remaining_plan_20261026.json)で実行済み。保存出力を持つ元workerは保持し、この古いlaunchを再実行しない。
- 2026-10-25の保存検証と001を維持した他4本の起動は、[当時の継続処理](../../studies/exp005_implementation/run_corpus_four_20261025.py)で実行済み。この古い入口を再実行しない。
- 後続の学習・比較を含む元の実行入口は[run_execution.py](run_execution.py)。旧data出力を前提とするため、そのまま再開せず、確認済み統合出力に接続したtrain Notebookを使う。

- 学習用wheel作成: [build Notebook](exp005_external_rebench_edit_sft_build.ipynb)（CPU、internet有効）
- 外部課題の依存環境準備と再開: [dependencies Notebook](exp005_external_rebench_edit_sft_dependencies.ipynb)（CPU、internet有効）
- 課題を分割したKaggle並列実行と保存・再開の制御: [parallel_dependencies.py](parallel_dependencies.py)。分割条件は[config.yaml](config.yaml)、移行状況は[実行記録](SESSION_NOTES.md)を参照する。

- データ取得: [prepare_external_inputs.py](prepare_external_inputs.py)
- 外部課題のPython・依存wheelの準備: [prepare_external_dependencies.py](prepare_external_dependencies.py)
- 学習wheelの構築: [prepare_training_wheels.py](prepare_training_wheels.py)
- データ分割・環境確認・教師生成: [exp005_external_rebench_edit_sft_data.ipynb](exp005_external_rebench_edit_sft_data.ipynb)
- 学習・checkpoint保存と再開: [exp005_external_rebench_edit_sft_train.ipynb](exp005_external_rebench_edit_sft_train.ipynb)
- adapterの適用確認と全件比較: [exp005_external_rebench_edit_sft_inference.ipynb](exp005_external_rebench_edit_sft_inference.ipynb)
- NotebookのPython sourceは同名の`.py`。入力のmanifestとSHAを確認してから実行する。

- ローカル容量整理後の入力保存範囲は[実行記録](SESSION_NOTES.md)を参照する。Kaggleでは固定コミットからソースを再取得する。
