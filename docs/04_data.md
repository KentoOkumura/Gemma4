# データ

確認日: 2026-10-10。ホスト提供データの内容と使い方は、[図付き解説](surveys/gemma4-host-data-guide_20261010.md)を参照。公開課題の8項目、修正前コード、コードグラフ、検索用ベクトル、実行環境、提出例を具体例と実測図3点で説明している。

データのパスと評価対象は[`project.yml`](../project.yml)、全ファイル一覧は[公式APIの取得記録](official/archive/host-data-20261010/files.json)、実ファイルの集計は[summary.json](../studies/gemma4_host_data/summary.json)を参照する。公式データ本体は`data/raw/`に置き、Gitへ保存しない。

## 公開データの基本構造

- `tasks.jsonl`: 1行1課題。問題文、修正前commit、参照解`patch`、検証テスト`test_patch`などを含む。
- `snapshots/`: 課題ごとの修正前コード。課題IDで対応付ける。
- `graphs/`、`embeddings/`: コード探索を助ける関係情報とベクトル。現在のAPI一覧ではリポジトリの末尾名と`base_commit`で対応付ける。
- `wheels/`、`docker/`、`sandbox/`: オフラインで課題を実行するための依存パッケージと環境設定。
- `sample_submission/`、`HARNESS_README.md`: エージェントの提出例と評価器の技術説明。

公開課題は129件、4リポジトリ、修正前のリポジトリとcommitの組は127種類。公開課題と非公開採点の違い、graph／embeddingの公式説明とAPI一覧のファイル数差は[図付き解説](surveys/gemma4-host-data-guide_20261010.md)に記録した。

## このドキュメント作成時に確認したローカルデータ

| 対象 | 確認範囲 |
| --- | --- |
| `data/raw/tasks.jsonl` | 全129件のキー、欠損、ID重複、件数、文字数を集計 |
| `data/raw/HARNESS_README.md` | 入力、ツール、環境準備、パッチ検証の説明を確認 |
| `data/raw/graphs/`、`embeddings/` | `requests_7205`に対応する各1ファイルを取得・確認 |
| `data/raw/docker/`、`sandbox/setup.py` | 公式テキストを取得・確認。実行していない |
| `data/raw/sample_submission/` | 設定・プロンプト・adapter設定JSONを取得。adapter重みは未取得 |

全snapshotと全graph／embeddingの一括取得は、この解説のためには行っていない。実験用に別途取得したファイルの状況は各実験の記録を参照する。[今回取得したファイルとSHA-256](../studies/gemma4_host_data/downloads.json)

## 開発評価と推論入力

現在は公開129課題を開発評価に使う。非公開テストは採点時に提供され、ローカルにある公開課題とは別の集合。追加学習前の分割方針は[検証方針](03_validation.md)を参照する。

推論では問題文、修正前コード、提供されるヒント、対応するgraph／embeddingを利用する。その評価対象の参照解や追加検証テストを推論へ混ぜない。参照解を使った環境確認と、エージェントの生成パッチの性能評価を区別する。[用途別の説明](surveys/gemma4-host-data-guide_20261010.md#8-開発学習推論評価で使う情報を分ける)

提出する`submission.zip`と、評価器が生成する`submission.parquet`も別物である。[公式評価メモ](official/evaluation.md)
