# exp006_budget_aware_official_tools

## 概要

Budget-Aware V10のprompt全文を公式toolsで使い、保存済みexp001との解決数の差と全課題の生成時間を評価する。親からのagent差分はsystem promptのみ。公開課題の採点には修復済み共通環境を使用する。

履歴対照の生成環境差と実行ごとの変動が残るため、単回結果だけで性能差を確定しない。実測結果と現行の解釈は[result.md](result.md#解釈)、公式提出は[初回採点結果](result.md#2026-10-27-公式提出の採点結果)と[再提出結果と前回比較](result.md#2026-10-30-再提出の採点結果と前回比較)、提出エラーの対応経緯は[Discussion調査](../../docs/surveys/gemma4-submission-system-errors_20261026.md#推奨する次の対応)を参照する。ユーザーによる[完了判断](result.md#ユーザー判断)を記録した。追加実行の予定はない。詳細は[SESSION_NOTES.md](SESSION_NOTES.md#次のアクション)。

## 正の記録

- 実験契約・実装方法: [requirements.md](requirements.md)
- 設定・系譜・固定入力: [config.yaml](config.yaml)
- 数値・実験status・実行証拠: [metrics.json](metrics.json)
- 解釈・ユーザー判断: [result.md](result.md)
- 作業履歴: [SESSION_NOTES.md](SESSION_NOTES.md)

## 実行入口

- 自己完結した公開評価Notebook: [inference.ipynb](exp006_budget_aware_official_tools_inference.ipynb)
- Jupytext編集元: [inference.py](exp006_budget_aware_official_tools_inference.py)
- 評価済みZIPをCPUでコピーする提出用Notebook: [submission.ipynb](exp006_budget_aware_official_tools_submission.ipynb)、[編集元](exp006_budget_aware_official_tools_submission.py)。公式採点までの結果は[result.md](result.md#2026-10-27-公式提出の採点結果)。
- Notebook変換・固定入力とZIPのローカル検証: [prepare.py](prepare.py)。モデル推論は実行しない。
- フル実行はKaggleで行う。準備・検証コマンドは[SESSION_NOTES.md](SESSION_NOTES.md)を参照。
