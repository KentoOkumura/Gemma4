# 初期セットアップ記録

作業日: 2026-10-09（Asia/Tokyo）。依頼範囲はテンプレートのコピーとコンペ初期情報の記入。

## コピー元と初期化

- コピー元: `/home/kento/work/kaggle/Kaggle-Template`
- コピー先: `/home/kento/work/kaggle/Gemma4`
- コピー元commit: `77d03a00a2bf1b98d43f715e07bcf80dcd66ffd2`。コピー時の作業ツリーは変更なし。
- Git管理対象ファイルをコピー。元のGit履歴・仮想環境・キャッシュ・秘密情報は含めていない。
- コピー先で独立したGitリポジトリ（`main`）を初期化。初期情報整備の終了時点ではremote設定・commit・pushは未実施だった。
- 同日の追加依頼により、[KentoOkumura/Gemma4](https://github.com/KentoOkumura/Gemma4)をprivateで作成し、`origin`に設定。初期設定をこのリポジトリの`main`へ保存する。
- コピー先のPythonプロジェクト名を `gemma4-developer-agent` に設定。依存パッケージはテンプレートのlockを継承。
- Kaggle ownerはローカル認証設定の公開ユーザー名 `kentookumura` を確認して記入した。秘密値は保存していない。

## 公式情報の確認

| 資料 | 取得方法と確認範囲 |
| --- | --- |
| [Overview](https://www.kaggle.com/competitions/gemma-4-developer-agent/overview) | 検索経由の公式ページ本文で概要・日程・賞金・評価を確認。検索キャッシュ由来のため最新の変更は再確認する |
| [Leaderboard](https://www.kaggle.com/competitions/gemma-4-developer-agent/leaderboard) | 公式ページのpublic/private分割説明を確認 |
| [公式スターターInput](https://www.kaggle.com/code/ryanholbrook/getting-started-gemma-4-developer-agent/input) | データ構成とhidden testの説明を確認 |
| [公式データ](https://www.kaggle.com/competitions/gemma-4-developer-agent/data) | CLIでファイル一覧の先頭200件と下記3ファイルを取得。全件一覧ではない |
| [Rules](https://www.kaggle.com/competitions/gemma-4-developer-agent/rules) | 本文未取得。制約を他コンペから流用していない |

## 取得ファイルの証拠

rawファイルはGit除外。以下のSHA-256は取得時の実ファイルから計算した。

| ファイル | bytes | SHA-256 |
| --- | ---: | --- |
| `data/raw/tasks.jsonl` | 1984455 | `e4b3fd60f69dbc2b9213e54eeb9636db78aefe92c1d06269d73d9f5f8f3c8ad6` |
| `data/raw/HARNESS_README.md` | 49356 | `3d6e57a13234cb4e783ba24eaab486459af76e0923ea4c6607cd41cc8961bbbb` |
| `data/raw/sample_submission/agent.yaml` | 438 | `c7fbbbbdc44778419be8e9f53a85800eeb17d0cf151e0846c46e107401b72034` |

タスク129件、8項目、重複ID 0件を確認。集計は[データ仕様](../04_data.md)を参照。モデル重み、snapshots、graphs、embeddings、依存wheel、サンプルの参照先は未取得。

再取得する場合のコマンド例（リポジトリルートで実行）:

```bash
PYTHONDONTWRITEBYTECODE=1 UV_CACHE_DIR=/tmp/uv-cache uv run kaggle competitions download gemma-4-developer-agent -f tasks.jsonl -p data/raw -q
PYTHONDONTWRITEBYTECODE=1 UV_CACHE_DIR=/tmp/uv-cache uv run kaggle competitions download gemma-4-developer-agent -f HARNESS_README.md -p data/raw -q
PYTHONDONTWRITEBYTECODE=1 UV_CACHE_DIR=/tmp/uv-cache uv run kaggle competitions download gemma-4-developer-agent -f sample_submission/agent.yaml -p data/raw/sample_submission -q
```

このCLIの単一ファイル取得は保存先にbasenameで保存する。取得後にファイル名・ハッシュを確認する。

## 未決定・未対応の設定

| 項目 | 状態・理由 |
| --- | --- |
| `data.test_dir` | hidden testは採点時だけ利用可能。ローカルの架空ディレクトリを指定しない |
| `data.score_rows` | hidden課題数は概数のみ。ZIPには固定行数の指定なし |
| `defaults.primary_validation` / `defaults.n_folds` | 実験の学習・検証分割を決めてから設定 |
| `submission.id_column` / `submission.target_columns` | ZIPには該当しないCSV専用項目。テンプレート側の形式対応が必要 |
| `runtime.kaggle.time_limit_hours` | Notebookセッション上限は未確認。全課題のagent予算12時間で代用しない |
| ZIPの提出検証・記録 | `validate_submission.py` と `record_submission.py` のローカルファイル読込はCSV前提。実装変更は今回の範囲外 |

追加した `agent`・`evaluation`・`timeline` セクションはコンペ情報の記録用で、既存スクリプトはまだ参照しない。

## 検証

- `uv sync --locked --extra dev`: コピー先の仮想環境へ依存関係を導入。
- `uv lock --offline`: Pythonプロジェクト名の変更を反映。依存パッケージの版は継承。
- `make validate-template`: 成功。設定、戦略索引、調査索引、実験サマリー、Markdownリンク、数式記法を検査。
- `uv run python scripts/validate_project.py --expected-competition gemma-4-developer-agent`: 成功（template mode）。
- `uv run --locked --extra dev pytest -q tests/test_repository_layout.py tests/test_scaffold.py tests/test_validate_project.py`: **61 passed**。
- 変更したテストのRuff lint・format検査: 成功。
- `make validate-config VALIDATE_ARGS="--expected-competition gemma-4-developer-agent"`: 上表に記した6つのTODOと空の `submission.target_columns` により失敗。strict検証済み・提出可能とは扱わない。
- rawデータ3ファイル、仮想環境、ルートの `submission.zip` がGit除外されることを確認。コピー元の変更なし、テンプレートファイルのコピー漏れなし。

初期情報の整備が完了した段階。実験、Notebook push・実行、Kaggle提出、規約同意操作は行っていない。
