# exp001_budget_fit_baseline

## 概要

保存済みBudget-Fit Single Agentの4ファイルを保持し、公開課題のパッチ生成と公式採点、gold・空パッチによる環境確認を行う。追加学習は行わない。

初回attemptを主集計に固定し、課題ごとにパッチ、ログ、trace、JUnit、時間とエラーを保存する。公開課題での開発評価に加え、[初回の公式提出](result.md#初回の公式提出)で非公開課題の評価結果を取得した。実行間の変動は未検証。

公開課題の実行、評価環境の原因調査・CPU監査・保存パッチの再採点、初回公式提出のPublic LB取得を記録した。ユーザーの完了判断は[result.md](result.md#ユーザー判断)、数値と証拠は[metrics.json](metrics.json)を参照する。関連変更の保存と後続比較時の案内は[SESSION_NOTES.md](SESSION_NOTES.md#次のアクション)に記録する。

## 正の記録

- 設定・系譜: [config.yaml](config.yaml)
- 契約・判断履歴・受け入れ条件: [requirements.md](requirements.md)
- 実験status・数値・構造化した証拠: [metrics.json](metrics.json)
- 結果の解釈・ユーザー判断: [result.md](result.md)
- コマンド・進捗: [SESSION_NOTES.md](SESSION_NOTES.md)
- 公開データのEDA・成功と失敗の原因: [分析レポート](../../docs/surveys/gemma4-public-eda-exp001-errors_20261010.md)

## 実行入口

- [推論・開発評価Notebook](exp001_budget_fit_baseline_inference.ipynb)
- [Jupytext percent source](exp001_budget_fit_baseline_inference.py)
- [CPUでの評価環境監査](exp001_budget_fit_baseline_audit.ipynb) / [source](exp001_budget_fit_baseline_audit.py)
- [保存済みパッチのCPU再採点](exp001_budget_fit_baseline_rescore.ipynb) / [source](exp001_budget_fit_baseline_rescore.py)
- [提出ZIP作成用CPU Notebook](exp001_budget_fit_baseline_submission.ipynb) / [source](exp001_budget_fit_baseline_submission.py)
- 学習なし。公開課題のGPU生成後にCPU監査と保存済みパッチの再採点を実施し、公式提出の採点結果を取得した。GPU再生成は実施していない。
- 生成したKaggle packageで公式データ・モデル・wheelhouseを接続する。出力の正は `artifacts/`。ZIPはKaggle working rootにもコピーする。
- 再開時は過去outputの `artifacts/` を接続し `runtime.resume_dir` を設定する。異なるmanifestや変更済みの課題証拠を拒否し、途中で止まった初回attemptを保持する。
