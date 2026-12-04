# exp007_scored_v9_external_comparison

## 概要

公開 V9 の提出物と Budget-Fit を、学習元との重複を除いた同じ外部課題で比較し、課題ごとの初回パッチを採点した。学習、指示、生成設定が同時に変わるため、差は構成全体に帰属する。ユーザーは V9 を次の評価候補に残すと判断した。[結果と判断](result.md#ユーザー判断)

## 正の記録

[実験契約](requirements.md)・[設定と系譜](config.yaml)・[数値と実行証拠](metrics.json)・[結果と判断](result.md)・[実行メモ](SESSION_NOTES.md)

## 実行入口

[学習例の復元](exp007_scored_v9_external_comparison_audit.ipynb)、[課題の重複監査](audit.py)、[非重複課題の初回評価](exp007_scored_v9_external_comparison_inference.ipynb)。監査で確定した ID を推論に渡す。

[公式提出用 Notebook](exp007_scored_v9_external_comparison_submission.ipynb) は評価済み ZIP をコピーし、入出力のハッシュを照合する。公式提出は採点を完走した。[公式提出の結果](result.md#公式提出の結果)
