# exp002_issue_reproduction_verification

## 概要

問題文の期待動作を同じ確認で修正前後に検証する指示が、親の対象テスト中心の指示より解決数を増やすか比較する。

指示の遵守と期待値の正しさは実行traceで確認する必要がある。確認の追加が同じ実行予算を消費するため、時間切れや未完了も含めて比較する。

## 正の記録

- [契約・変更範囲・受け入れ条件](requirements.md)
- [設定と系譜](config.yaml)、[数値・実行状態・証拠](metrics.json)
- [結果と限界・ユーザー判断](result.md)、[時系列と現在の案内](SESSION_NOTES.md)

## 実行入口

- [exp002_issue_reproduction_verification_inference.ipynb](exp002_issue_reproduction_verification_inference.ipynb) / [Jupytext source](exp002_issue_reproduction_verification_inference.py)
- [取得済み親結果との比較](compare_parent.py)
- [CPU入力確認Notebook](exp002_issue_reproduction_verification_input_check.ipynb)
- [保存済み129パッチのCPU再採点Notebook](exp002_issue_reproduction_verification_rescore.ipynb)
- [修復後の同条件比較](compare_rescored.py)

旧生成結果を保持し、修復済み環境での保存パッチ再採点・全出力監査・同条件比較を終了した。[ユーザー判断と結果の限界](result.md#ユーザー判断)を参照し、指示変更の採用は保留する。追加比較は新たな依頼時に検討する。次アクションは[SESSION_NOTES.md](SESSION_NOTES.md#次のアクション)を参照。
