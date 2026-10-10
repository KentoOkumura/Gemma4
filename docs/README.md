# ドキュメント

このディレクトリには、公式資料、検証・再現性の説明、保存資料、完了した調査など、作業内容に応じて参照する文書を置きます。対象が明示されたbacklog候補の実装では、この一覧を先に横断せず、`AGENTS.md`の引き継ぎ手順に従います。

- `01_competition.md`: コンペ概要、目的、提出形式。
- `02_metric.md`: 評価指標の理解とローカル実装メモ。
- `03_validation.md`: 公開129課題による開発評価、環境確認、追加学習前の分割方針。
- [04_data.md](04_data.md): データ構造、取得状況とホスト提供データ解説への入口。
- `05_workflow.md`: 実験、記録、提出の手順。
- `06_reproducibility.md`: seed、並列処理、GPU/CPU、Kaggle bootstrap、SHA記録の再現性ガード。
- [evaluation_comparison.md](evaluation_comparison.md): 保存済みの評価指標を、比較条件・ファイルハッシュ・処理単位を照合して比較する手順。
- `agent-playbooks.md`: 作業内容から利用するskillを選ぶための参照入口。
- `glossary.md`: コンペや実験管理で使う用語。
- 未着手候補と戦略索引はリポジトリ直下の [`backlog/`](../backlog/) に置く。
- `official/`: 公式ルール、データ説明、メトリックメモ、Kaggle API で取得した公式ページ要約。
- `discussions/`: Kaggle ディスカッションのアーカイブと要約。
- `notebooks/`: `kaggle-notebook-fetch`で取得した公開Notebookとmetadata。
- `papers/`: 関連論文または論文要約。
- `surveys/`: 完了した実験調査、モデル説明、OOF／結果EDA、特徴量・failure mode、複数実験比較、論文・公開Notebook調査。`surveys/README.md`を上位仮説・実験番号・種類・トピック別の検索入口とする。
- `images/`: ドキュメントから参照する図や画像。

## コンペ固有の設定

- [初期セットアップ記録](official/setup.md): コピー元、取得資料、確認結果、未決定項目。
- [公式規約](official/rules.md): APIで取得した原文と主要条件。
- [ZIP提出の検証・記録](official/submission.md): 検査対象、実行コマンド、未検証範囲。
- [公開事例調査](surveys/gemma4-validation-submission_20261009.md): Notebook・Discussionに基づく検証方針。
- [公開NotebookとDiscussionの解説](surveys/gemma4-public-evaluation-guide_20261009.md): 5件の資料の構成・評価方法・結果の読み方を3点の図で説明。
- [公式評価メモ](official/evaluation.md): ZIP提出と採点環境の一次情報。
- [ホスト提供データの内容と用途](surveys/gemma4-host-data-guide_20261010.md): 課題、snapshot、graph、embedding、実行環境、提出例を、実測図3点と具体的な修正課題で解説。

機械可読な設定は[`project.yml`](../project.yml)を正とします。公式情報、評価指標、CV設計、データ仕様の説明は上記の`01_competition.md`から`04_data.md`を参照し、この索引には設定値を重複記録しません。

## 保存した外部資料の検査

取得したDiscussion原文・公開Notebook・内容を固定した調査入力コピーは、`project.yml`の`documentation.archived_paths`へリポジトリルートからの相対パスを登録すると、既定の数式・ローカルリンク検査から除外できます。個別ファイル、または原文だけを置いたディレクトリを指定します。ワイルドカードは使いません。設定は空の一覧から始まり、保存先を変更した場合も登録パスを更新します。

自分で編集する索引、要約、実験記録を除外対象へ含めないでください。除外した原文も、`check-markdown-math`へファイルを明示指定すれば検査できます。数式の記法と検証手順は[AGENTS.md](../AGENTS.md#markdown-と-notebook-の数式)を参照してください。

## ローカルリンクの検査

`task validate-template`（`task`がない場合は`make validate-template`）で、ローカルファイルとMarkdownの見出しへのリンクを検査します。ローカルにない実験生成物は、既存実験の`artifacts/`配下で、Gitの追跡対象ではなくignoreされている場合だけ、未取得・未検証のリンクとして件数と一覧を表示します。通常の文書・sourceやGit追跡ファイルの欠損はエラーです。

生成物も配置した環境でリンク先の存在を確認するときは、未取得の生成物もエラーにする次の検査を使います。生成物の内容やSHAの確認は、各実験の契約に従って別に行います。

```bash
uv run python scripts/check_markdown_links.py --require-generated
```
