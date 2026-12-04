# exp007_scored_v9_external_comparison 結果

採点済み公開 V9 は外部38課題のうち **17件（44.7%）**、学習なしの対照 Budget-Fit は **15件（39.5%）** を初回で解決した。V9 の純増は2件、解決率の差は5.3ポイントで、事前に定めた「2件以上の純増」を満たした。[実験契約](requirements.md#成功条件と停止条件)

## 仮説

公開 V9 だけが解決する課題数が、学習なし対照だけが解決する課題数を上回るかを、学習元との重複を除いた同一の課題で確かめた。

## 重複の確認

V9 の学習 Notebook V2 と同じデータ版・入力上限で選択を再現し、訓練52例（30件のプルリクエスト）と損失確認8例（6件）を特定した。元の学習では52例を循環して217例を処理し、メモリ不足によるスキップは0件だった。[学習例の出典表](artifacts/training_provenance.csv)・[公開学習 Notebook V2](https://www.kaggle.com/code/ayush04barai/lora-step-2?scriptVersionId=366776559)

外部38課題と照合したところ、元のプルリクエスト、マージコミット、リポジトリの別名、問題文、修正内容に重複する課題はなかった。重複なし38件、重複あり0件、判定不能0件。V9 の推論前にこの38件を固定した。[課題別の監査表](artifacts/overlap_audit.csv)・[固定した課題ID](assets/eligible_ids.json)

## 課題ごとの得失

| 初回の採点結果 | 課題数 | 一方だけが解決した課題 |
| --- | ---: | --- |
| 両方が解決 | 14 | |
| V9 のみ解決 | 3 | `prometheus/client_python#666`、`dynaconf/dynaconf#811`、`pallets/click#1615` |
| 対照のみ解決 | 1 | `pallets/click#1617` |
| 両方が未解決 | 20 | |

38件中18件を占める Click では、ともに7件を解決し、成功した課題が1件ずつ入れ替わった。他の20件では V9 が10件、対照が8件を解決した。[38課題の比較表](artifacts/paired_results.csv)・[集計値](artifacts/paired_summary.json)

| リポジトリ | 課題数 | V9 解決 | 対照解決 | 差 |
| --- | ---: | ---: | ---: | ---: |
| pallets/click | 18 | 7 | 7 | 0 |
| alteryx/woodwork | 5 | 4 | 4 | 0 |
| prometheus/client_python | 4 | 2 | 1 | +1 |
| dynaconf/dynaconf | 3 | 2 | 1 | +1 |
| Delgan/loguru | 2 | 0 | 0 | 0 |
| niconoe/pyinaturalist | 2 | 0 | 0 | 0 |
| tefra/xsdata | 2 | 0 | 0 | 0 |
| Galileo-Galilei/kedro-mlflow | 1 | 1 | 1 | 0 |
| opendatacube/odc-geo | 1 | 1 | 1 | 0 |

## 実行証拠

公開 V9 は過去に採点された ZIP と内部の重みを SHA-256（ファイル内容を照合するハッシュ値）で確認し、同じ ZIP を非公開の Kaggle 入力に保存した。学習なし対照は exp005 の保存済み初回結果を使った。両構成で基盤モデル、修正前のコード、採点するテスト、採点方法を照合した。V9 は全38件で生成パッチとテスト報告を取得し、対照と同じテスト項目を使って合否を検算した。未評価・基盤障害はともに0件だった。[採点版の公開出力](https://www.kaggle.com/code/ayush04barai/version-1-added-adaptor?scriptVersionId=366835192)・[Kaggle 推論 V1](https://www.kaggle.com/code/kentookumura/exp007-scored-v9-external-inference)・[実行証拠](metrics.json)

| 補助指標 | V9 | 学習なし対照 |
| --- | ---: | ---: |
| 生成の時間切れ | 0件 | 1件 |
| 空パッチ | 1件 | 4件 |
| 38件の生成時間合計 | 2時間24分39秒 | 記録なし |
| 1件あたりの生成時間の中央値 | 3分46秒 | 記録なし |

V9 は Kaggle の NVIDIA L4 を4基使用した。環境準備と採点を含み、Notebook の最終ログは起動から約3時間33分28秒に記録された。[Kaggle 実行ログ](artifacts/inference_v1_output/kernel.log)・[採点結果とパッチのハッシュ一覧](artifacts/paired_evidence_sha256.json)

## 解釈

今回の純増2件は2つのリポジトリで得られた。比較では学習済み重み、プロンプト、生成設定を一緒に切り替えたため、差は公開 V9 の構成全体に対する結果である。外部38課題は各課題を1回ずつ試した固定集合で、再実行時の変動は未測定。[実験契約](requirements.md)

## 公式提出の結果

チームは外部評価に使った ZIP を、同じ提出用 Notebook V1 から2回提出した。公開順位表（Public Leaderboard）のスコアは、初回（ref `59043745`）も再提出（ref `59131659`）も **0.17** だった。12月1日の照会時点で両提出とも採点が完了し、Private スコアは未公表だった。[チームの提出履歴](../../SUBMISSIONS.md)

同じ ZIP に対する公開元 V9 のスコアは **0.22**（ref `58154452`）だった。チーム内の再提出では初回の公開スコアが再現した。公開元との差 0.05 の原因は、これらの集計スコアだけでは特定できない。[提出別スコアと ZIP の照合記録](metrics.json)

同じ ZIP のチーム3回目の提出（ref `59201526`）は `complete`、Public 0.17。前の2回の Public はいずれも 0.17。[提出別記録](metrics.json)

## ユーザー判断

2026-11-28、ユーザーはこの結果を受け、**採点済み公開 V9 を次の評価候補に残し、exp007 を完了**と判断した。
