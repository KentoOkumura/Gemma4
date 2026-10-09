# データ

確認日: 2026-10-09。公式データは `data/raw/` に置き、Gitへ保存しない。設定は[`project.yml`](../project.yml)、取得内容は[初期セットアップ記録](official/setup.md)を参照。

## 取得・確認済みファイル

| ローカルパス | 内容 | 状態 |
| --- | --- | --- |
| `data/raw/tasks.jsonl` | 公開開発課題129件、8項目 | 実ファイルの件数・キー・ID重複を確認 |
| `data/raw/HARNESS_README.md` | 公式評価環境・提出仕様 | 初期設定に必要な章を確認 |
| `data/raw/sample_submission/agent.yaml` | 公式サンプルのroot設定 | 参照用に単体取得。関連ファイルは未取得 |

`agent.yaml` は `prompts/`、`configs/`、`sub_agents/`、adapterを参照している。現時点のローカルコピーだけでは実行・提出できない。

## 公開課題のスキーマ

| 項目 | 用途 |
| --- | --- |
| `instance_id` | 課題ID。129件内の重複0件 |
| `repo` | 元のGitHubリポジトリ |
| `base_commit` | 修正前のcommit |
| `problem_statement` | エージェントへ与える問題文 |
| `hints_text` | 補助的な文脈。利用条件は実験時に確認 |
| `patch` | 公開課題の参照解 |
| `test_patch` | 検証用テストの差分 |
| `created_at` | 元のissue等の作成日時 |

以下は取得した `tasks.jsonl` の実測集計。

| リポジトリ | 課題数 |
| --- | ---: |
| fastapi/fastapi | 67 |
| Textualize/rich | 48 |
| psf/requests | 13 |
| encode/httpx | 1 |
| 合計 | 129 |

## 未取得の関連データ

公式データ説明には `snapshots/`（修正前コード）、`graphs/`（コードの関係）、`embeddings/`（検索用ベクトル）、`wheels/`（オフライン依存）、`docker/`、`sandbox/`、`sample_submission/` が案内されている。これらの一括取得やモデル重みの取得はまだ行っていない。[公式スターターのInput説明](https://www.kaggle.com/code/ryanholbrook/getting-started-gemma-4-developer-agent/input)

## 分割

公開課題は開発用。hidden testは採点時に差し替えられ、ローカルでは未取得。公式説明では約120課題でpublic/privateに分割されるが、これは概数であり提出ファイルの固定行数として設定しない。[公式スターターのInput説明](https://www.kaggle.com/code/ryanholbrook/getting-started-gemma-4-developer-agent/input)

## 推論入力の制約

問題文と対応する修正前コードを入力とし、公式が許可した補助情報だけを使用する。参照解と検証用テストは学習・評価の用途を分け、評価対象の推論へ混ぜない。出力は課題ごとの修正パッチで、評価器が `id`・`prediction` のParquetを生成する。[公式Harness説明書](https://www.kaggle.com/competitions/gemma-4-developer-agent/data?select=HARNESS_README.md)

## 未実施の確認

コードsnapshot・graph・embeddingの整合性、issue間の類似性、欠損・重複commitの詳細分析、hidden testとの分布差は未検証。件数とキーの確認だけで探索的データ分析が完了したとは扱わない。
