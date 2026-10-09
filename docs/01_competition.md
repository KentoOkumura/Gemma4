# コンペ概要

確認日: 2026-10-09（日本時間）。機械可読設定は[`project.yml`](../project.yml)、評価仕様は[公式評価メモ](official/evaluation.md)を参照する。

## 基本情報

| 項目 | 内容 |
| --- | --- |
| コンペ | Google - The Gemma 4 Developer Agent Competition |
| 主催 | Google DeepMind |
| 公式ページ | [Kaggle Overview](https://www.kaggle.com/competitions/gemma-4-developer-agent/overview) |
| 課題 | Gemma 4でリポジトリを調査し、ソフトウェアの問題を修正するエージェントを開発する |
| 入出力 | 問題文とリポジトリを受け取り、修正パッチを生成する |
| 提出 | エージェント設定を含む `submission.zip` |
| 評価 | Resolution Rate（課題の解決率）、高いほど良い |
| 賞金 | 本コンペ65,000米ドル（1位37,000、2位18,000、3位10,000） |

出典: [公式Overview](https://www.kaggle.com/competitions/gemma-4-developer-agent/overview)。別の[Paper Track](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/overview)は任意参加で、賞金35,000米ドル。本リポジトリの対象は指定された本コンペとする。

## スケジュール

| 項目 | 公式日程（UTC） | 日本時間（JST） |
| --- | --- | --- |
| 開始日 | 2026-09-23（時刻未確認） | 日付のみ公表のため時刻換算なし |
| 論文提出締切・任意 | 2026-11-12 23:59 | 2026-11-13 08:59 |
| 参加締切・規約同意 | 2026-11-25 23:59 | 2026-11-26 08:59 |
| チーム統合締切 | 2026-11-25 23:59 | 2026-11-26 08:59 |
| 最終提出締切 | 2026-12-02 23:59 | 2026-12-03 08:59 |

出典: [公式Timeline](https://www.kaggle.com/competitions/gemma-4-developer-agent/overview/timeline)。更新される可能性があるため、締切前に再確認する。

## 提出と制約

- ZIPのルートに `agent.yaml` を配置する。プロンプト、ツール設定、skills、任意のLoRA（Low-Rank Adaptation: 少数の追加パラメータによるモデル調整）を同梱できる。
- モデル・評価環境・サイズ制約は[公式評価メモ](official/evaluation.md)にまとめた。
- 評価器が生成する `submission.parquet` と、参加者が提出するZIPを混同しない。ZIPにはCSVのID列・ターゲット列・固定行数という指定はない。
- L4を使うNotebookはinternet無効が必要。公式案内ではL4×4、GPUメモリ合計96 GB、GPU quota消費は従来機の2倍とされている。[公式Overview](https://www.kaggle.com/competitions/gemma-4-developer-agent/overview)

## 現在の準備状況

- [公式規約](official/rules.md)を認証済みKaggle APIで取得した。チーム・提出上限・外部データ・公開条件は同文書を参照。
- 公開129課題を開発評価に使う方針をユーザーが承認済み。[検証方針](03_validation.md)
- [ZIPの静的検証・履歴記録](official/submission.md)に対応済み。
- 規約同意・参加登録状態の確認、Notebookの実行環境確定、最初の実験、モデル推論、Kaggle提出は未実施。
