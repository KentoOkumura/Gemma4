# 公式評価メモ

確認日: 2026-10-09。公式資料の要約であり、実行による検証はまだ行っていない。

## 出典

- [Overview / Evaluation](https://www.kaggle.com/competitions/gemma-4-developer-agent/overview/evaluation)
- [HARNESS_README.md](https://www.kaggle.com/competitions/gemma-4-developer-agent/data?select=HARNESS_README.md): Kaggle CLIで取得。ローカル保存先は `data/raw/HARNESS_README.md`。取得証拠は[setup.md](setup.md)を参照。
- [公式Getting Started Notebook](https://www.kaggle.com/code/ryanholbrook/getting-started-gemma-4-developer-agent): 実装を始める際の参照入口。今回は実行していない。

## 提出と採点

公式Overviewが指定する提出物は `submission.zip`。ルートの `agent.yaml` からGoogle ADK（Agent Development Kit）の宣言的な設定を読み、評価器が課題ごとのパッチを生成する。評価器内部の結果ファイルは `submission.parquet`（`id`、`prediction`）。この2種類のファイルを区別する。

採点はResolution Rate。修正を適用し、必須テストが成功した課題数を評価対象課題数で割る。詳細な成功条件はHarness説明書 §8、運用上の解釈は[評価指標](../02_metric.md)を参照。

## モデル・実行環境

Harness説明書 §§2–4による主要条件:

| 項目 | 条件 |
| --- | --- |
| 基盤モデル | 全agentで `gemma-4-31b-it-qat-w4a16-ct` を使用 |
| LoRA | 任意。含める場合はPEFT形式の設定とsafetensors重み |
| 提出サイズ | 展開後3 GiB以下。adapterを含む。取得した公式実装の境界を採用 |
| GPU | NVIDIA L4×4、合計96 GB VRAM |
| context上限 | 32,768 tokens |
| Docker sandbox | 各コンテナ4 GiB RAM、2 vCPU、ネットワークなし |
| 設定 | sandbox外へ出るパスや任意のPython entrypointは不可 |

ツールやskillの許可範囲、設定キーの詳細は同説明書を参照する。汎用ADKの仕様をそのまま適用しない。

## 時間予算の区別

Overviewでは**全課題のパッチ生成に合計12時間**。sandboxの準備を含み、パッチ検証時間は含まない。

一方、Harness説明書 §7 の `eval_config.yaml` にある課題ごとのagent実行時間は、sandbox準備後から数える。これらは対象範囲が異なるため、準備時間の扱いを混同しない。Notebookセッションの時間上限は別途確認する。

## 公式例との照合

公式サンプルの `agent.yaml` を参照用に取得した段階。ZIPのcompile、推論実行、採点結果の一致確認は未実施。テンプレート付属のCSV checkerではこの照合はできない。

## 2026-10-09の追加確認

[公式APIの全ページ本文](archive/competition-pages.json)と公式wheelを取得済み。規約は[規約要約](rules.md)、実装に照らした制約とZIP検証の範囲は[提出仕様](submission.md)を参照。12時間は全hidden課題のagent予算であり、Notebookセッション上限の代替値にしない。
