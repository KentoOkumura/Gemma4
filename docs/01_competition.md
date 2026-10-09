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

## 初期設定時点の未確認事項

1. [Rules](https://www.kaggle.com/competitions/gemma-4-developer-agent/rules)本文は今回の取得方法では確認できなかった。チーム人数上限、日次提出上限、最終選択数、外部データ・外部モデルの利用条件、受賞時の公開義務は未確認。
2. アカウントの規約同意・参加登録状態は確認していない。APIからファイルを取得できたことを参加登録完了の根拠にはしない。
3. Notebookセッション自体の時間上限とaccelerator指定値は未確認。全課題のエージェント実行予算とは別に確認する。
4. 学習方法、公開課題の分割、最初の実験は未決定。[検証方針](03_validation.md)を参照。
5. CSV向け提出検証・履歴記録のZIP対応は未実装。[README](../README.md#このコンペでの初期状態)に制限を記載した。
