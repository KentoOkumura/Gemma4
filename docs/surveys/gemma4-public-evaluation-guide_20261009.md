---
title: Gemma 4 公開NotebookとDiscussionの評価方法
date: '2026-10-09'
types:
- survey
hypotheses: []
experiments: []
topics:
- validation
- public-notebooks
- agent-evaluation
status: final
summary: 公式の2課題確認、Budget-Fitの設定、129課題の比較、環境修復後の124課題、v19の31課題内訳を解説し、現行の検証方針との関係を示す。
---

# Gemma 4 公開NotebookとDiscussionの評価方法

公開資料を読む際は、提出ZIPを作れること、エージェントが課題を解けること、公式採点で得点できることを順に確認する。公式Getting Startedは評価器の使い方、Budget-Fitは単一エージェントの設定、3件のDiscussionは設定や構成を比較するための実行結果を示している。

比較に役立つのは、公開課題での解決数、同一設定の反復、時間切れや空パッチの内訳である。129課題・環境修復後の124課題・31課題の部分集合・公式の非公開課題は対象が異なるため、成功率だけで資料間の優劣を決めない。

## 対象と読み順

確認日: 2026年10月9日。数値は公開原文の報告値であり、このリポジトリでの再実行結果ではない。公開資料の実験番号や版名は、元の比較を特定するために使用する。

- 対応する上位仮説: なし
- 対象実験: なし

| 読む順序 | 資料 | 形式 | 主に理解すること |
| --- | --- | --- | --- |
| 1 | [Getting Started / Ryan Holbrook](https://www.kaggle.com/code/ryanholbrook/getting-started-gemma-4-developer-agent) | 公式Notebook | モデル起動、パッチ生成、テスト、ZIP作成の関係 |
| 2 | [Budget-Fit Single Agent / Wilmer E. Henao](https://www.kaggle.com/code/verracodeguacas/gemma-4-agent-budget-fit-single-agent) | 公開Notebook | 時間とツール回数を設定し、探索から編集へ移る指示 |
| 3 | [設定比較 / Ayush Thakur](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/746250) | Discussion | 129課題での設定比較と反復変動 |
| 4 | [モデル比較 / Ruijie Zhu](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/747168) | Discussion | 正解パッチと空パッチで環境を確認する方法 |
| 5 | [構成比較 / yiyu0716](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/747696) | Discussionと関連Notebook | 複数版の比較、31課題と129課題の関係、採点版への対応 |

後半3件は実験結果を紹介するDiscussionである。yiyu0716については、[v19の全ソースを示すNotebook](https://www.kaggle.com/code/yiyu0716/g4-v19-complete-harness-source)も参照する。

## パッチ生成と採点の関係

課題の入力は、問題文、必要に応じたヒント、修正前のリポジトリである。指定モデル `gemma-4-31b-it-qat-w4a16-ct` を使うエージェントがツールでコードを調べ、編集する。評価器は生成した差分を別の修正前リポジトリへ適用し、採点用テストで解決可否を判定する。公式指標のResolution Rateは、解決した課題数を評価対象課題数で割った値である。[公式評価仕様](../official/evaluation.md)

![ZIP作成、課題内の編集、採点用テストを示す評価の流れ](../images/gemma4-public-evaluation/evaluation-flow.png)

**図1。** ZIP作成だけのNotebookは、図の最初の段階までを実行する。エージェント自身が途中で実行する確認用テストと、評価器の採点用テストは役割が異なる。正解パッチや採点用の `test_patch` は推論エージェントへ渡さない。

公式の合計12時間は、全課題のパッチ生成とsandbox準備の予算であり、評価器のパッチ検証時間を含まない。Notebookの実行時間、課題ごとの時間上限、公式採点での合計時間をそれぞれ確認する。[主催者の時間予算に関する回答](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/743663)

## 公式 Getting Started

### 処理の順序

Google ADK（Agent Development Kit）で設定したエージェントを公式評価器で動かす例である。モデル推論には、推論サーバーを動かすライブラリvLLMを使用する。コードグラフは、関数などの定義や呼び出し関係を表す。

1. 配布されたwheelhouseからパッケージを導入する。
2. `sample_submission` を書き込み可能な場所へコピーし、生成設定を更新する。
3. 公開課題とコードグラフを読み、グラフ関数の呼び出し例を示す。
4. 指定Gemmaの推論サーバーを起動し、モデルと任意のadapterを登録する。
5. `Evaluator` でパッチ生成とテストを行う。
6. 課題ごとの結果を確認し、エージェント設定をZIPへまとめる。

評価対象は `SAMPLE_TASKS = tasks[:2]` である。129課題を読み込んでも、この例は先頭2課題だけを実行する。[保存済みNotebook](../notebooks/gemma-4-developer-agent/ryanholbrook__getting-started-gemma-4-developer-agent/getting-started-gemma-4-developer-agent.ipynb)

### この例から確認できること

モデル・ツール・リポジトリ・評価器がつながり、課題別のパッチとテスト結果を得られることを確認できる。2件での成功率は構成の性能判断には不十分であり、学習・評価分割を示す例でもない。

保存版は `temperature: 0.2`、`top_p: 0.95`、`max_output_tokens: 16384`、`thinking_budget: 4096`、`include_thoughts: true` を設定する。公式例の設定であり、最適値を比較検証した結果ではない。サーバー設定や評価器の版も比較条件へ含める。

## Budget Fit Single Agent

### 何を変更するNotebookか

単一エージェントの設定と指示を4ファイルとしてZIPへ書き出す。Notebook自体はモデルを読み込まず、129課題の評価器も実行しない。作者が別に行った実行の分析を、時間・ツール回数・指示へ反映した構成である。[保存済みNotebook](../notebooks/gemma-4-developer-agent/verracodeguacas__gemma-4-agent-budget-fit-single-agent/gemma-4-agent-budget-fit-single-agent.ipynb)

| 設定 | 保存版の値 | 意図 |
| --- | --- | --- |
| 課題ごとの時間上限 | 8分 | 調査・編集に必要な時間を確保する |
| ツール呼び出し上限 | 28回 | 解けない課題で探索を続けすぎるのを抑える |
| turnsの上限 | 80 | モデル呼び出しを伴う会話を無制限に続けない |
| コマンドのtimeout | 240秒 | 対象テスト等の実行時間を確保する。作者は検証側のtimeoutとの関係も説明 |
| 最大出力長 | 8,192トークン | 入力と出力が32,768トークンの上限に収まる余地を増やす |
| 生成設定 | temperature 0.2、top-p 0.95 | 公式例に近い設定を維持する |
| 思考関連の設定 | thinking_budget 4,096、include_thoughts true | 思考を有効にする設定を維持する |

指示の中心は、問題文にある名前やエラーメッセージから対象を探し、12回目のツール呼び出しまでにソースを編集することである。編集後は対象を絞ったテストで確認し、パッチを提出する。探索の区切りはプロンプト上の指示であり、編集をプログラムで強制しているわけではない。

コードグラフの3ツールは `agent.yaml` に登録されている一方、プロンプトでは呼び出さないよう指示する。この保存版を「グラフツールを削除した構成」と説明すると実装と異なる。

### 評価をどう読むか

作者は129課題の実行履歴から、4分では最終的に解ける課題でも編集が間に合わない例があり、探索を続けるだけの課題は成功しにくいと説明する。ただし、Notebookには129課題すべての評価表が含まれているわけではない。ZIP作成の成功はパッチの正しさを意味しない。

8分を約120課題すべてが使い切ると、課題内の実行だけで16時間になる。作者は多くの課題が早く終了した採点実行で12時間以内に収まったと報告する。8分という値だけから、別構成や非公開課題でも完走すると判断しない。

yiyu0716のDiscussionには、同じBudget-Fitパッケージを評価した結果として47件／129件が記載される。この結果を引き継いだv23は独立した追加実行ではない。[関連評価](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/747696)

## Ayush Thakurの設定比較

### 比較条件と結果

2026年10月6日の投稿。指定GemmaをCoreWeaveの32基のB40 GPUへ分散して評価し、全比較の分母を公開129課題に固定する。エラー・未完了も分母に含む。生成設定、時間上限、ツール、解析エージェントを主に1要素ずつ比較する。[保存済み原文](../discussions/gemma-4-developer-agent/gemma-4-developer-agent-746250-gemma-4-agent-experiments-sampling-thinking-time-limits-and-tool-ablations.md)

基準E9はtemperature 0.2、top-p 0.95、thinking_budget 4,096、思考内容の出力有効。生成設定の比較は60分、50ツール呼び出し、80 turnsの条件で行う。

| 比較 | 解決数 | 読み取れる範囲 |
| --- | --- | --- |
| 基準E9 | 48／129 | 生成設定比較の出発点 |
| temperature 0.0 | 47／129 | 基準との差は1件 |
| temperature 0.4／1.0 | それぞれ51／129 | 各1回の観測では基準より3件多い |
| 思考無効化 | 23／129 | この条件では大きく減少 |
| E12から思考内容の出力を無効化 | 35／129 | 設定キーが実行系で何を変えるかも確認が必要 |

時間上限の比較では6分で37件、10分で46件、15分で54件、20分で49件、60分で51件が解決した。15分がこの実行で最多だったことは分かるが、常に最適という証拠ではない。原文の冒頭要約には60分も54件とする記述がある一方、結果表はE12を51件とするため、ここでは識別子付きの結果表の値を使用する。

手動プロンプトのE35は50件、解析エージェント追加のE36は51件、ツール回数を50から25へ減らしたE37は36件だった。解析担当追加の1件差は反復が必要だが、回数削減では速度と解決数の交換が観測されている。

### 反復とグラフ検索をどう読むか

グラフ検索追加のE32は50件で、過去の比較対象E30は55件だった。ただし、E30と同じ設定を再実行したE34は48件である。意味検索21回はすべて空結果だった。5件減ったことをグラフ検索一般の効果とせず、使われた索引・ツールと反復変動を合わせて読む。

![異なる研究内での同一設定の再実行結果を並べた図](../images/gemma4-public-evaluation/repeated-runs.png)

**図2。** 左はAyushのE30と反復E34、右はyiyu0716のv19・15分条件の2回。パネル間は異なる環境・構成であり、性能順位を示さない。各ペアの差は観測された反復変動で、信頼区間や一般的な変動幅ではない。

投稿末尾にはKaggleのL4 GPU 4基での12課題実測もある。作者が運用上選ぶ5.5分／課題は実測と余裕を踏まえた設定で、公式の課題単位制限ではない。B40上の15分比較をそのまま公式採点の時間設定へ移さない。

## Ruijie Zhuのモデル比較

### 評価可能な環境を確認する

2026年10月8日の投稿。公開129課題のうち、正解パッチを適用したときにテストが成功し、空パッチでは失敗するよう、ローカル環境を修復できた124課題を対象にする。残り5課題はローカルで採点可能にできなかった。[保存済み原文](../discussions/gemma-4-developer-agent/gemma-4-developer-agent-747168-stronger-models-barely-beat-gemma-4-31b-in-this-harness-teacher-comparison-on-12.md)

これにより、正解を書いても環境が原因で失敗する課題を比較から外せる。ただし124課題は環境条件を満たすよう選んだ集合で、129課題すべての成功率とは意味が異なる。

### 固定した条件と結果

同じエージェント設定、swegemma 0.2.7、32k context（1回の推論で扱う入力と出力の上限）、25分／50ツール呼び出しで、Gemmaを2回、DeepSeek V4 ProとQwen3.6-27Bを各1回比較する。時間測定では1課題を1プロセスで実行する。

| モデルと実行 | 解決数 | 中央値の課題実行時間 |
| --- | --- | --- |
| Gemma 4 31B 1回目 | 54／124 | 5.2分 |
| Gemma 4 31B 2回目 | 53／123 | 5.2分 |
| DeepSeek V4 Pro | 58／124 | 3.5分 |
| Qwen3.6-27B | 59／123 | 3.9分 |

集合の出発点は124課題でも、一部実行結果は123を分母とする。原文の値を保持し、全行を124へ書き換えない。共通123課題では、Gemmaの2回の実行で19課題の成功・失敗が入れ替わったという報告がある。

より強いモデルでも同じ実行条件では改善が小さかったという観測である。評価器、入力の説明、context、呼び出し上限が結果を制約したという説明は作者の解釈で、原因を単独で検証した結果ではない。外部モデルの結果は公式提出スコアでもない。

## yiyu0716の構成比較とv19

### Discussionと全ソースNotebook

2026年10月9日のDiscussionは、複数版の変更点、31課題評価、129課題評価、時間切れ、空パッチ、公式スコアをまとめる。ローカルには投稿がPPUと記すAlibabaのカードを使い、過去実行ではカード数や同時実行数が異なる。[保存済み原文](../discussions/gemma-4-developer-agent/gemma-4-developer-agent-747696-time-budget-and-thinking-gemma-4-coding-agent-experiments.md)

関連する[v19全ソースNotebook](https://www.kaggle.com/code/yiyu0716/g4-v19-complete-harness-source)は、[採点された元NotebookのVersion 1](https://www.kaggle.com/code/yiyu0716/g4-pack-yiyu-v19-fixed-trace-t7p5?scriptVersionId=356344238)に対応する11ファイルを示し、同じZIPを出力する。全ソースNotebook自体が別に採点されたわけではない。Public LB（公開リーダーボード）0.17は、作者が確認した元の7.5分設定の提出に対応する。

### v19の修正手順

最上位の編集エージェントが、共有セッションの解析担当を呼び出して修正箇所と方針を受け取る。短い再現コードの実行経路を追い、実際に通った関数を編集対象の根拠にする。標準の `edit_file` を使わず、`run_command` 経由で専用スクリプトによるSEARCH／REPLACEを行う。対象文字列の一致回数とPython構文を確認し、最後に差分を確認して提出する。[保存済み全ソース](../notebooks/gemma-4-developer-agent/yiyu0716__g4-v19-complete-harness-source/g4-v19-complete-harness-source.ipynb)

元の採点版は7.5分、100ツール呼び出し、120 turns、temperature 1.0、top-p 0.95、top-k 64、最大出力2,048トークン。設定ファイルには `thinking_budget: 4096` と `include_thoughts: false` が併記され、作者はこの版を思考Offと分類する。設定キーの名前や値だけで思考が有効だと判断しない。

### 31課題と129課題の関係

v19の15分条件での44件／129件と49件／129件は、それぞれ31課題の段階と残り98課題を合わせた結果である。14件／31件と18件／31件はその内訳で、独立した別の反復ではない。

![公式の2件確認、全129件、条件付き124件、31件部分集合と公式非公開課題の関係](../images/gemma4-public-evaluation/evaluation-sets.png)

**図3。** 資料ごとに評価対象の決め方が異なる。Ruijieの124課題とyiyu0716の31課題の相互の重なりは図では指定していない。公式採点の課題は別の非公開リポジトリ由来である。

| v19の結果 | 条件 | 解決数・スコア | 解釈 |
| --- | --- | --- | --- |
| ローカル129課題 1回目 | 15分、思考Off | 44／129 | 31課題内訳は14／31 |
| ローカル129課題 2回目 | 15分、思考Off | 49／129 | 31課題内訳は18／31 |
| ローカル129課題 | 8分、思考Off | 44／129 | 時間切れ28件。15分とは条件が違う |
| 元の公式提出 | 7.5分設定 | Public LB 0.17 | ローカル129課題とは評価対象が違う |

思考を両担当に4,096トークン設定したv19thも47件／129件だったが、時間切れは49件に増えた。Ayushの思考有効化による改善と矛盾と決めず、構成・実行環境・時間制限の違いを確認する。v18からv19のスコア差も、実行経路の追跡だけの効果を測った結果ではない。

## このリポジトリで使う評価方法

現行方針の正本は[検証方針](../03_validation.md)。公開129課題をプロンプト・ツール・構成の開発評価に使い、失敗・未完了・環境エラーを含めて分母を固定する。調整に使わないholdout（未使用の評価集合）は現段階では確保していない。繰り返し使った公開課題の成績は、独立した未知課題への性能を直接示すものではない。

| 公開例から参考にする点 | このリポジトリでの扱い |
| --- | --- |
| 公式例の2課題実行 | 動作確認の例として使う。性能の主集計は129課題 |
| Ayushの分母固定 | 主指標の分母を129に固定し、エラーも保持する |
| Ruijieの正解・空パッチ確認 | 検証側で環境を確認する。問題のある課題も主集計から自動除外しない |
| yiyu0716の失敗内訳 | 時間切れ、空パッチ、テスト失敗、例外を課題別に記録する |
| 同一設定の反復変動 | 僅差で判断が変わる場合に再実行し、成功課題の一致・不一致を見る |

公開課題はFastAPI 67件、Rich 48件、Requests 13件、HTTPX 1件と偏るため、リポジトリ別の内訳も記録する。課題集合、モデル、評価器の版、依存関係、変更する要素以外の設定と実行環境を揃える。

実験値は `metrics.json`、解釈は `result.md`、時系列は `SESSION_NOTES.md` へ記録する。現在の実験状況は[実験サマリー](../../experiment_summary.md)と各実験の正本で確認する。追加学習へ進む場合には、その前に学習・評価分割を決める。

## 図と数値の再利用

図は説明用に作成し、別条件の結果をひとつの性能順位にしない。数値と参照ファイルのSHA-256は[図の入力と出典](../../studies/gemma4_public_evaluation/evidence.json)、描画処理は[生成スクリプト](../../studies/gemma4_public_evaluation/render_figures.py)に保存する。SVG版は拡大・編集用、PNG版は文書内表示用である。

- [評価の流れ SVG](../images/gemma4-public-evaluation/evaluation-flow.svg)
- [同一設定の反復 SVG](../images/gemma4-public-evaluation/repeated-runs.svg)
- [評価対象の関係 SVG](../images/gemma4-public-evaluation/evaluation-sets.svg)

公式仕様と取得資料は[既存の検証方針・提出仕様レポート](gemma4-validation-submission_20261009.md)、[公開Notebook一覧](../notebooks/README.md)、[Discussion一覧](../discussions/README.md)を参照する。
