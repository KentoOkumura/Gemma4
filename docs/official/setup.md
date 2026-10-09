# 初期セットアップ記録

現行の準備状況は末尾の「追加依頼による更新」を参照。以下の初期セットアップ時点の未対応・失敗記録は当時の履歴として残す。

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

## 初期セットアップ時点の未決定・未対応（履歴）

| 項目 | 状態・理由 |
| --- | --- |
| `data.test_dir` | hidden testは採点時だけ利用可能。ローカルの架空ディレクトリを指定しない |
| `data.score_rows` | hidden課題数は概数のみ。ZIPには固定行数の指定なし |
| `defaults.primary_validation` / `defaults.n_folds` | 実験の学習・検証分割を決めてから設定 |
| `submission.id_column` / `submission.target_columns` | ZIPには該当しないCSV専用項目。テンプレート側の形式対応が必要 |
| `runtime.kaggle.time_limit_hours` | Notebookセッション上限は未確認。全課題のagent予算12時間で代用しない |
| ZIPの提出検証・記録 | `validate_submission.py` と `record_submission.py` のローカルファイル読込はCSV前提。実装変更は今回の範囲外 |

追加した `agent`・`evaluation`・`timeline` セクションはコンペ情報の記録用で、既存スクリプトはまだ参照しない。

## 初期セットアップ時点の検証（履歴）

- `uv sync --locked --extra dev`: コピー先の仮想環境へ依存関係を導入。
- `uv lock --offline`: Pythonプロジェクト名の変更を反映。依存パッケージの版は継承。
- `make validate-template`: 成功。設定、戦略索引、調査索引、実験サマリー、Markdownリンク、数式記法を検査。
- `uv run python scripts/validate_project.py --expected-competition gemma-4-developer-agent`: 成功（template mode）。
- `uv run --locked --extra dev pytest -q tests/test_repository_layout.py tests/test_scaffold.py tests/test_validate_project.py`: **61 passed**。
- 変更したテストのRuff lint・format検査: 成功。
- `make validate-config VALIDATE_ARGS="--expected-competition gemma-4-developer-agent"`: 上表に記した6つのTODOと空の `submission.target_columns` により失敗。strict検証済み・提出可能とは扱わない。
- rawデータ3ファイル、仮想環境、ルートの `submission.zip` がGit除外されることを確認。コピー元の変更なし、テンプレートファイルのコピー漏れなし。

初期情報の整備が完了した段階。実験、Notebook push・実行、Kaggle提出、規約同意操作は行っていない。

## 追加依頼による更新

2026-10-09、規約・公開事例の調査とZIP対応の追加依頼を反映。

- 認証済みKaggle APIの `competition_list_pages` でRules・General rulesを含む全10ページを取得。[原文と要約](rules.md)
- 公開Notebook 6件、Discussion 7件とコメント、公式wheel 2件を取得した。[調査報告](../surveys/gemma4-validation-submission_20261009.md)
- ユーザーが公開129課題を開発評価に使う方針を承認。[現行の検証方針](../03_validation.md)
- `submission.format: agent_zip` を追加し、静的検証・履歴記録・Task/Make・提出チェックスキルを対応させた。[検証範囲](submission.md)
- CSV専用項目、hidden testのローカル保存先、Notebookセッション上限は明示的なnullとし、ZIP形式でのstrict検証に対応。セッション上限は実行環境を決める際に確定する。
- モデル重みや課題snapshotは未取得。規約同意、モデル推論、学習、Kaggle Notebook push・実行、提出は行っていない。

### 追加対応の検証結果

- `make test-common`: 633 passed。
- その後のAgentTool参照テスト追加、診断CSVを提出物と誤認しない修正、テスト入力の自己完結化を含む対象回帰テスト: 109 passed（`test_agent_submission`、`test_submission_check_helper`、`test_validate_project`、`test_record_submission`、`test_validate_submission`）。
- `make validate-template`、`make validate-config VALIDATE_ARGS='--expected-competition gemma-4-developer-agent'`、`make validate-surveys`、`make check-skills`: 成功。
- 変更したPythonのRuff lint・format確認: 成功。
- Makeのdry-runで、検証・提出コマンドの既定ファイルが `submission.zip` になることを確認。実際の提出コマンドは実行していない。Task CLIは未導入のためTaskfileの実行確認は未実施。
- 公式compiler・モデル推論・採点の実行確認は未実施。静的検証の範囲は[ZIP検証](submission.md)に記録。
- GitHubリポジトリがprivateであること、コピー元 `Kaggle-Template` が未変更であることを確認。

### L4実行設定・運用手順の修正

2026-10-09、GPU運用の確認と修正依頼を反映。

- 公式APIの`competition_list_pages`でUpgraded Acceleratorsを再確認した。利用条件は[コンペ概要](../01_competition.md)、実行手順は[kaggle-platform](../../.agents/skills/kaggle-platform/SKILL.md#gemma-4-developer-agent-competitionのl4利用)を参照。
- `project.yml`にGPU Notebookの既定acceleratorを指定した。CPU Notebookは実験側でGPU無効とmachine shapeの解除を指定する。
- L4のGPU有効・internet無効・接続コンペを、設定検証・Notebook準備・push前のmetadata検証で確認するよう変更した。
- Notebook実行時のGPU名・台数・メモリ確認と、quota消費倍率を確認する手順をskillに追加した。
- 検証: `make test-common`は648 passed。`make check-skills`、skill-creatorの`quick_validate.py`、`make validate-config VALIDATE_ARGS='--expected-competition gemma-4-developer-agent'`、変更したPythonのRuff lint・format確認が成功。
- Kaggle Notebookのpush・実行は行っていない。L4の実機割り当てとGPUメモリは未検証。
