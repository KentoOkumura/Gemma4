---
title: Gemma 4 最終週の公開 Notebook と Discussion から見た解決率と採点の再現性
date: '2026-11-28'
types:
- survey
hypotheses:
- HYP-20261009-01
- HYP-20261014-01
experiments:
- exp005_external_rebench_edit_sft
- exp006_budget_aware_official_tools
topics:
- public-notebooks
- discussions
- validation
- fine-tuning
status: final
summary: 31Bの学習済みLoRAを含むV9の公式採点0.22を確認。同一ZIPの11回は0.12～0.20。公開129課題の参照パッチは依存関係の補完で74件から105件へ増え、増分31件はすべてFastAPIだった。旧0.29の採点修正とGPU故障について主催者回答を確認した。
---

# Gemma 4 最終週の公開 Notebook と Discussion から見た解決率と採点の再現性

2026年11月28日午前（日本時間）、Google - The Gemma 4 Developer Agent Competition の公開情報を確認した。

## 結論

- **31B の学習済み LoRA を含む提出で 0.22 を確認した。** LoRA は基盤モデルの一部に低ランクの重みを追加して学習する手法。Ayush Barai の V9 は提出 ID、公式スコア、実行出力内の非ゼロ重みまで一致する。同条件で adapter の有無を反復した結果は掲載されておらず、0.22 のうち学習に由来する差は推定できない。[採点された V9](https://www.kaggle.com/code/ayush04barai/version-1-added-adaptor?scriptVersionId=366835192)
- **公開リーダーボードの 0.02 差は構成を選ぶには小さい。** 同一 ZIP を11回採点した参加者の表では、最低 0.12、最高 0.20。ローカルでも思考予算の短縮で正しいパッチが増えた課題と失われた課題が各9件あった。比較には、同じ課題での改善・悪化の両方と同じ設定での再実行幅が必要になる。[再提出の公開表](../../studies/gemma4_public_updates_20261128/paired/board_draws.csv)・[150課題での比較](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/762144)
- **環境修正による解決数の変化はモデルの差を上回り得る。** 参加者が公開した課題別 CSV では、同じ参照パッチが Kaggle の環境修正前に74/129件、修正後に105/129件通った。増えた31件はすべて FastAPI。環境を変えた測定では、古いパッチも新しい環境で再採点する意味が大きい。[課題別 CSV](../../studies/gemma4_public_updates_20261128/envfix/gold_check_results.csv)・[評価キットの説明](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/762302)

## 公開 Notebook

| Notebook と版 | 確認できた結果 | 比較の読み方 |
| --- | --- | --- |
| [Version 1 added Adaptor V9](https://www.kaggle.com/code/ayush04barai/version-1-added-adaptor?scriptVersionId=366835192) | 31B、rank 16、90モジュール。非ゼロの重みを格納し提出 58154452 が **0.22**。同版の実行出力にある学習時の検証損失は 0.0150 → 0.0035 | 最新 V10 は11月27日更新。取得時の提出欄に数値なし。V9 の 0.22 と、11月27日更新の学習元 V3 の検証損失 0.0150 → 0.0034 は別の実行。[V9 出力抜粋](../../studies/gemma4_public_updates_20261128/lora/v9_packaging_output.txt)・[V3 学習結果](../../studies/gemma4_public_updates_20261128/lora/trained_adapter/result.json) |
| [A setting change looks like a rerun V1](https://www.kaggle.com/code/sankalpsthakur/gemma-4-agent-a-setting-change-looks-like-a-rerun?scriptVersionId=374070507) | 同一設定の反復で成否が変わったのは延べ481組中42組（8.7%）。31B の思考予算を4,096から1,024にした23課題は9件 → 10件、平均実行時間は278秒 → 232秒 | 元の条件と変更後を同じ課題で比較。反復比較には同じ実行を共有する組があり、481組は独立な481課題を意味しない。別の24課題では各ターンの本文にツール呼び出し番号を書く指示を足すと8件 → 0件。著者はツールを呼ばずに本文だけを返し、実行が終了した例を報告。[変更ごとの結果](../../studies/gemma4_public_updates_20261128/paired/paired_reads.csv)・[再実行](../../studies/gemma4_public_updates_20261128/paired/rerun_discordance.csv) |
| [What moved the score and what didn't V11](https://www.kaggle.com/code/dheerajpiduru/what-moved-the-score-and-what-didn-t-e4b-31b?scriptVersionId=374697655) | 著者による同一31B設定の再提出は0.20、0.17。31B の操作列を学習した E4B の1番目の adapter は、保留29課題×3回で素のモデルの6/87件に対して3/87件。28回のツール上限に達した実行は6件 → 76件 | E4B のこの比較では、探索を長く続けても正しい編集に到達しなかった。2番目の学習はメモリ不足で未完了。3番目も評価の反復数が違うため、同じ分母の比較には1番目を採った。数値は作者の実験記録 |
| [rich_3894 V91](https://www.kaggle.com/code/evgendvorkin/gemma-4-rich-3894-41-42-42-42?scriptVersionId=375001715) | タイトルの **41/42 → 42/42** は1課題のテスト合格数。同じ6課題の比較では P19 と P20 がともに2件解決。著者が Requests の1課題で、空パッチでもインストール済みパッケージへのテストが通る例を報告 | 1課題で修正が効いた証拠と、複数課題の解決率を区別できる。公開版の最高表示は過去の V41 で0.20。[採点版](https://www.kaggle.com/code/evgendvorkin/gemma-4-rich-3894-41-42-42-42?scriptVersionId=368927856) |
| [Budget-Aware Short-Prompt V36](https://www.kaggle.com/code/flexonafft/gemma-4-budget-aware-short-prompt?scriptVersionId=374795935) | 最新ソースは思考1,024トークン、最大28回のツール呼び出し、1課題10分。Notebookの最高表示は旧 V31 の0.20 | 最新版の短い指示や10分設定で0.20を再現したとは読めない。[V31](https://www.kaggle.com/code/flexonafft/gemma-4-budget-aware-short-prompt?scriptVersionId=371435506) |

採点の揺れは1人の最高値だけで判断しなくてよい。Sankalp Thakur の公開表を同じ ZIP のハッシュ先頭8桁で集計すると、11回の内訳は0.12が1回、0.15が5回、0.17が4回、0.20が1回。参加者による公開採点数58課題の推定を使うと、およそ1件が0.017に相当する。58は公式確定件数として扱っていない。[公開表](../../studies/gemma4_public_updates_20261128/paired/board_draws.csv)・[公開版の照合記録](../../studies/gemma4_public_updates_20261128/notebook_versions.json)

## Discussion と主催者発表

| 論点 | 確認できたこと | 判断に使える範囲 |
| --- | --- | --- |
| 公開順位と旧0.29 | 11月28日の公式順位表では19チームが0.24で並び、次点は0.22。主催者 Ryan Holbrook は11月18日に過大採点を生む不具合の修正、20日に対象の再採点完了を説明した | 最新投稿の「解ける隠し課題は14～15件に限られる」は参加者の仮説。公開順位からは、同点のチームが同じ課題を解いたかも分からない。[順位表の取得値](../../studies/gemma4_public_updates_20261128/main_leaderboard_top.csv)・[主催者回答](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/760126)・[11月28日の投稿](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/762442) |
| 0.00 と採点待ち | 同じ ZIP が0.20、0.18、0.00（正常終了表示）になった報告に、主催者は11月24日、10月12日以降の故障 GPU を隔離し、影響を受けた約125提出を再実行すると回答。別の11月19日の告知は当時の提出から表示まで通常20～24時間、約94%が24時間以内としていた | 0.00 の事例と通常の再提出変動には異なる証拠がある。告知後に約29時間かかったという参加者報告もあり、告知の時間を現在の保証に使えない。抽出した投稿では全件の GPU 再実行完了や、12時間超過時の部分採点への変更を確認できなかった。[故障の回答](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/761004)・[待ち時間の告知](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/760471)・[部分採点の質問](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/761995) |
| 推論手順と正しいパッチ | Moran Zavdi は150課題・計1,350実行の調査を公開。思考予算の比較は同じ150課題・1シードで行い、4,096 → 1,024トークンで正しいパッチを明示提出できた件数は22 → 28。最終パッチが正しかった件数は48 → 48で、9件の新規成功と9件の悪化が相殺した | 明示提出率には変化があっても、その設定で解決できる課題の総数は増えなかった。[Discussion](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/762144) |
| 小型モデルでの編集 | Deepak Thanam は E4B が40課題中27～29件で正しいファイルに到達し、編集ツール呼び出しの約40%が置換元文字列の不一致で失敗したと報告。別チームの114課題では、E4B の思考予算ゼロの基準設定が16件、独自構成の最高が15件。同じ設定の10回は11～15件だった | 前者ではファイルの特定後に編集が成立するかが比較点になる。後者の未調整44課題では独自構成が5～6件、基準が4件で、対象によって順序も変わる。[40課題比較](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/761941)・[114課題比較](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/760014) |

小型モデル賞（E2B・E4B）の主催者 Notebook が11月27日 UTC に出力した CSV は1,563チームで、最高0.12が2チーム。賞は最終選択2件のうち eligible な提出の非公開テスト成績で決まる。メインの0.24とは参加条件が異なる。[主催者 Notebook](https://www.kaggle.com/code/ryanholbrook/gemma-4-developer-agent-small-model-leaderboard?scriptVersionId=375033094)・[取得 CSV](../../studies/gemma4_public_updates_20261128/small_model/leaderboard.csv)・[賞の条件](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/751104)

## ローカル評価に使える証拠

11月27日の評価キットから参照パッチの課題別ファイルを再集計した。参照パッチは各課題に用意された正解の修正で、この表はテスト環境の動作を測る。129件のうち74件が両条件で成功、31件が修正後だけ成功、24件が両方失敗した。Docker の124/129件は作者による別環境の報告である。[データセット](https://www.kaggle.com/datasets/yusuketogashi/gemma4-developer-agent-local-eval-kit)・[元の CSV](../../studies/gemma4_public_updates_20261128/envfix/gold_check_results.csv)

| リポジトリ | 課題数 | Kaggle 環境のまま | 依存関係を補完後 |
| --- | ---: | ---: | ---: |
| FastAPI | 67 | 31 | 62 |
| Rich | 48 | 42 | 42 |
| Requests | 13 | 1 | 1 |
| HTTPX | 1 | 0 | 0 |
| 合計 | 129 | 74 | 105 |

自分たちの exp006 でも、同じ ZIP の公開スコアは0.15と0.12だった。exp005 の現行 v13 は学習なしの対照との全167課題の比較で新規成功がなく、11月28日にユーザーが不採用とした。公開 V9 は別の提出物であり、学習元との重複を確認した上で外部38課題の対照と比較する案をバックログに登録した。[自分たちの提出履歴](../../SUBMISSIONS.md)・[exp006 の結果](../../experiments/exp006_budget_aware_official_tools/result.md)・[exp005 の判断](../../experiments/exp005_external_rebench_edit_sft/result.md#ユーザー判断)・[候補の索引](../../backlog/KAGGLE_DIRECTION.md#未着手バックログ)

## 対象と証拠範囲

- 対応する上位仮説: `HYP-20261009-01`（探索・編集・検証の手順）、`HYP-20261014-01`（外部修正課題による追加学習）。対象実験は exp005 と exp006。今回の公開情報から両仮説の採否は決められない。
- 前回の横断調査は10月30日。今回は11月28日に見えた最新実行順100件（11月17～28日 UTC）、スコア順20件、Discussion の最近の活動順4ページ・重複除外80件を調べた。両 Notebook 一覧には重複がある。更新順は初回公開日順と異なる。[前回調査](gemma4-next-step-after-exp006_20261026.md)・[Notebook 最新順](../../studies/gemma4_public_updates_20261128/notebooks_recent.csv)・[スコア順](../../studies/gemma4_public_updates_20261128/notebooks_score_order.csv)・[Discussion 一覧](../../studies/gemma4_public_updates_20261128/discussions_recent.csv)
- 反復測定、学習時と推論時の結果、評価環境、公式順位に根拠があるものを優先。Notebook 10件の現行ソースを保存し、追加で採点済み V9 の公開ページと実行出力を確認した。Discussion は16件の本文と API が返す全ページのコメントを保存した。削除済みコメントの内容は不明。モデルの再実行や非公開テストの課題別照合は行っていない。[Notebook 版・ソース一覧](../../studies/gemma4_public_updates_20261128/notebook_versions.json)・[Discussion 原文](../discussions/gemma-4-developer-agent/)
