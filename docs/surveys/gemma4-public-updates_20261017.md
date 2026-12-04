---
title: Gemma 4 公開Notebook・Discussionの最新動向と実装証拠
date: '2026-10-17'
types:
- survey
hypotheses:
- HYP-20261009-01
- HYP-20261014-01
experiments:
- exp004_budget_control_local_edit
- exp005_external_rebench_edit_sft
topics:
- public-notebooks
- discussions
- agent-evaluation
- fine-tuning
status: final
summary: 公開一覧217 Notebook・216 Discussionから18ソースと22本文を確認し、高LB確認で1ソースを追加。Budget-Aware V10の0.22、新規SuperAgent Reproduction V1の0.20を採点版と照合。BM25比較の0%は公式検索を再現しない。31課題比較、QLoRA完走、モデル・環境の公式更新も整理した。
---

# Gemma 4 公開Notebook・Discussionの最新動向と実装証拠

確認日: 2026-10-17、日本時間18時台。対象は Google - The Gemma 4 Developer Agent Competition。

2026-10-26の追加調査: [exp006後の公開情報再調査と次の実験方針](gemma4-next-step-after-exp006_20261026.md)に、同一ファイルのLB変動、GemmaLocの修正実験、編集SFTの優先順位を整理した。本稿は10月17日時点の記録として保持する。

同日の追加調査: [採点済み0.22・0.20と現在の実装の比較](gemma4-scored-public-agents-comparison_20261017.md)に、exp001と完全一致する設定、promptの差分、exp004 v2の途中結果とv3未実行の現状、取り入れる価値と実験境界を整理した。

## 結論

1. **編集の早さだけでなく、正しい編集に至るかを測る必要がある。** 未編集の課題が減っても解決数の増加は小さいという参加者の分析がある。同じ31課題での別の比較でも、Budget-Fitと改良promptはともに9件、検索・編集補助を追加した2条件は各8件だった。現在の編集制御の比較では、制御が実際に働いたかと解決率を両方確認することが重要。
2. **公開QLoRAには学習完走の証拠が出ている。** 10月16日更新のNotebookは、T4×2・56学習例・最大1,024 tokenで1 epochを完走し、Richの12例の損失が0.8420から0.6128へ低下。公開ログとJSONを取得して照合した。ただし公式モデルでの推論と課題解決率は未検証。現在の外部データ・8,192 token・BF16学習の代替になるという証拠ではない。
3. **「LoRAが効かない」は確定していない。** 10月15日の主催者回答は、adapterが適用されていること、rank 64までの採点成功、公式starterと採点環境の設定対応を説明している。自分のadapterについて確率分布の変化、起動メモリ、長い入力を確認する方針は妥当。
4. **12B・E4B・E2Bが公式に追加された。** 1提出内では全agentが同じモデルを使う。小型モデルで時間配分を変える選択肢は増えたが、12Bの提出失敗報告もあり、31Bからの置換の優位性は未確定。
5. **公開スコア・検索精度・学習損失を混同しない。** 追加確認でBudget-Aware V10の0.22と、新規SuperAgent Reproduction V1の0.20を採点版に紐づけて確認。「LB 0.24」というタイトルのNotebookは公開最高スコア0.18で、現在のソースにはスコア表示がない。BM25比較の埋め込み側はデータ形式の不一致を検索失敗に数え、公式検索を再現していない。

## 対象と証拠範囲

- 対応する上位仮説: `HYP-20261009-01`（探索・編集・検証手順の効果）、`HYP-20261014-01`（外部修正課題による追加学習）。本調査だけではいずれも支持・棄却を決めない。
- 対象実験: [exp004_budget_control_local_edit](../../experiments/exp004_budget_control_local_edit/requirements.md)、[exp005_external_rebench_edit_sft](../../experiments/exp005_external_rebench_edit_sft/requirements.md)。契約への関係を考察し、実装・設定・採否は変更していない。
- 更新順の公開Notebook一覧217件、高vote順100件を取得。更新順一覧には2026-10-14 UTC以降の更新が45件ある。これは新規公開数ではない。
- Discussion一覧216件から、モデル・学習・時間予算・環境・評価に関係する22件の本文と全ページのコメントを保存。削除済みコメントは取得不能のまま保持。
- Notebook18件を取得し、主要な説明と関連コードを静的に確認。全217件のコード監査ではない。Kaggleのpullで得たセルには実行出力が付かないため、空のoutputsを未実行の証拠にはしない。
- 同日18時台の追加調査でスコア降順40件を取得、上位22件の公開メタデータ、主要6件の公開ページ用APIから採点版と表示スコアを確認。SuperAgent Reproductionのソース1件を追加保存した。これはコンペ全参加者のLeaderboard調査ではない。
- 2件のNotebookについて、公開outputから学習結果JSON3件・比較CSV2件と実行ログを追加取得。取得したNotebookのセルは実行していない。
- 生のコンペデータの再探索、モデルの実行、独立した性能再現、最新の全Leaderboard照合は行っていない。
- 取得範囲・日時・ソースと出力のSHA-256は[coverage.json](../../studies/gemma4_public_updates_20261017/coverage.json)、選定理由は[selection.json](../../studies/gemma4_public_updates_20261017/selection.json)。API取得ではHTTP 429による中断はなかった。Webでは一部本文を取得できず、認証済みKaggle APIの原文を使った。
- 追加確認の正本は[スコアと採点版の要約](../../studies/gemma4_public_updates_20261017/public_scores/scored_versions_summary.json)、[スコア降順一覧](../../studies/gemma4_public_updates_20261017/public_scores/score_order.json)、[新規取得ソースのSHA](../notebooks/gemma-4-developer-agent/jvnhonglei__gemma-4-superagent-reproduction/retrieval_20261017.json)。`GetKernelListDetails`と`GetKernelViewModel`の公開応答を保存した。前者の`bestPublicScore`だけでは現行版のスコアを決めず、後者の`bestSubmissionScore`・`submission.sourceScriptVersionId`・`kernelRun.id`を照合した。

本レポートのLBはPublic Leaderboardのスコア、SFTは教師あり微調整、LoRAは少数の追加パラメータによる微調整、QLoRAは量子化した基盤モデルにLoRAを学習する方式を指す。CPUでZIPを作るNotebookの成功と、モデル学習・課題解決・公式採点の成功は別に記録する。

## 1. 公開agentの比較から分かること

### 高いPublic LBが確認できた公開Notebookと採点版

2026-10-17 09:28 UTC前後の公開ページ用APIを確認。下表の日付はUTCのNotebook更新・実行日であり、採点日や初回公開日ではない。公開作成日時を取得できた場合だけ別記した。

| Notebook | 更新日 | 確認できた最高スコアと版 | 最新公開版の扱い |
| --- | --- | --- | --- |
| [Budget-Aware Coding Agent v2](https://www.kaggle.com/code/flexonafft/gemma-4-budget-aware-coding-agent-v2?scriptVersionId=357955943) | 10/13 | **0.22、V10** | 最新版と採点版が一致。submission 57139437。新規作成は9/26で、今回の新規Notebookではない |
| [SuperAgent Reproduction](https://www.kaggle.com/code/jvnhonglei/gemma-4-superagent-reproduction?scriptVersionId=358224038) | 10/14 | **0.20、V1** | 10/14作成の新しい公開Notebook。最新版と採点版が一致。submission 57170394 |
| [Budget-Fit Agent w/ Bounded Rescue](https://www.kaggle.com/code/lynnsakurai/gemma-4-budget-fit-agent-w-bounded-rescue) | 10/15 | 0.18、V2（358320692） | 最新358677131は**0.15**、submission 57230633。最高スコアと現行コードを混同しない |
| [Public Agent Ideas and Evidence](https://www.kaggle.com/code/dmitriigluzdov/gemma-4-public-agent-ideas-and-evidence) | 10/17 | 0.18、V1（358528774） | 最新359282691はsubmission ref 57302563があるが、応答にスコア数値がない。状態の理由は未確認 |
| [Baseline LB 0.24](https://www.kaggle.com/code/honghanhhh/gemma-4-baseline-lb-0-24) | 10/14 | **0.18、V3（355856877）** | タイトルは0.24だが公開最高表示は0.18。最新358348855の`submission`は返らず、現行版0.24の証拠ではない |
| [Single-Agent tuning](https://www.kaggle.com/code/lambdaderta/single-agent-tuning) | 10/16 | 0.17、V2（358766411） | 最新359129363にsubmission ref 57281809があるが、応答にスコア数値がない |

取得したスコア降順一覧では0.22が先頭。**新しい0.20の公開Notebookは確認できたが、0.22を上回る公開Notebookは今回の確認範囲で見つからない。** コンペ全体の最高スコアや非公開Notebookの性能を述べたものではない。Notebook作成日時は最初にpublicへ変更された時刻を保証しない。

SuperAgent Reproductionは31Bの単一agentで、28 tool calls・8分、temperature 0.2、最大8,192出力token、thinking budget 4,096。issueの要求文字列・例外・境界条件を最初に列挙し、12回目までに編集、限定したtestを最大2回、最後にdiffとpatchを確認するようpromptで指示する。tool一覧にgraph関連toolは残る一方、promptは使用しないよう指示している。追加学習の実装はない。0.20はこの構成の公式スコアとして確認できるが、個々の指示が改善原因であることは分離されていない。

Budget-Awareの0.22も、複数の検索をまとめる指示や編集失敗後の再試行などを含む構成全体の結果。0.18の別Notebookとの差を、特定のprompt文の効果と断定しない。

### 同じ31課題の比較は、promptや補助toolの優位をまだ示していない

[Dmitrii Gluzdov: Public Agent Ideas and Evidence](https://www.kaggle.com/code/dmitriigluzdov/gemma-4-public-agent-ideas-and-evidence)は10月17日更新。187 Notebookの索引に加え、4構成を同じ31課題・seed 1で比べた結果を公開している。本文と[取得した集計CSV](../../studies/gemma4_public_updates_20261017/outputs/dmitriigluzdov/local_screen_summary.csv)が一致した。

| 条件 | 解決数 | 基本構成に対する追加成功 / 失った成功 | 平均agent・準備時間 | agent時間切れ件数 |
| --- | --- | --- | --- | --- |
| Budget-Fit single agent | 9/31 | 基準 | 349.0秒 | 6 |
| Budget-aware prompt | 9/31 | 2 / 2 | 359.6秒 | 6 |
| Budget-Fit + 編集失敗時の補助・ファイル候補検索 | 8/31 | 1 / 2 | 373.7秒 | 9 |
| Budget-aware + 同じ補助tool | 8/31 | 2 / 3 | 390.5秒 | 13 |

[課題ごとの得失の集計](../../studies/gemma4_public_updates_20261017/outputs/dmitriigluzdov/paired_comparisons.csv)も照合。課題はpyairtable 7件、django-axes 7件、polyfactory 13件、bandit 4件で、作者の以前の評価に使っていなかった4リポジトリ。空パッチ0/31、参照解31/31との対照確認を本文に記載している。

ただし、実行環境はA100・1モデル・8クライアントの並行実行で、競技のL4×4逐次実行とは異なる。時間はagent処理・準備・終了処理を含み、採点と共有server起動を除く。時間切れから回収したpatchが合格する場合があるため、時間切れ件数を解決数から引かない。1 seed・4リポジトリの比較で、差がないと確定したわけではない。

**重要な実装上の限界:** Budget-Fit側の候補検索は8課題で使われたが、最初に誤ったroot pathを渡し、再試行して成功。改良prompt側では追加toolが使われなかった。編集失敗時の補助処理はどちらでも実行されていない。この比較は、未使用の編集補助方式そのものへの反証にはならない。

作者の最終配布ZIPはtemperatureを0.2から0に変更しており、上の比較構成そのものではない。紹介される0.22もflexonafftの元Notebookの観測スコアであり、このgreedy版の再現結果として扱わない。

### 「未編集を減らす」と「正しく修正する」は別の結果

[Found, not fixed（10月14日）](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/749198)は、default promptの71課題とBudget-Fitの112課題の履歴を分析した。

- 共通69課題で、source未編集は25件から7件、解決は26件から30件。
- Budget-Fitの未解決65課題のうち51件では編集が適用され、42件では参照解と同じファイルを編集。
- 一方でprompt、call数、時間、build、対象集合など9項目が異なり、投稿者も因果比較ではないと明記。

**解釈:** 編集を確保する意義はあるが、位置が合っていても内容が誤る課題が多い。「12回より8回で編集すれば良い」という一律短縮を支持する証拠にはならない。exp004では、既定の2条件比較で解決数を測り、未編集・編集失敗・誤修正・未使用の処理を解釈のために区別するのが適切。外部報告だけで契約を改訂しない。

### 実装として読む価値がある更新

| Notebook | 更新日（一覧のUTC日付） | 具体的な処理 | 確認した限界 |
| --- | --- | --- | --- |
| [Budget-Aware Coding Agent v2](https://www.kaggle.com/code/flexonafft/gemma-4-budget-aware-coding-agent-v2) | 10/13 | 独立した検索をまとめる、実装とcaller・testを狭く読む、失敗した編集のanchorを読み直す。2回失敗後は一意一致を確認して置換 | prompt上の指示。行動の強制や同条件の成功率改善は未確認 |
| [Baseline LB 0.24](https://www.kaggle.com/code/honghanhhh/gemma-4-baseline-lb-0-24) | 10/14 | 同種の同期・非同期実装、公開export、登録処理も確認。最後に未追跡ファイルを含む`git status`を確認 | 現行本文は0.22構成からのprompt変更と説明。タイトルだけで現行版0.24を認定しない |
| [Single-Agent tuning](https://www.kaggle.com/code/lambdaderta/single-agent-tuning) | 10/16 | 固定回数で段階を変える指示を外し、実際の残時間・call数、公開interfaceの動作確認を使う。48 calls、8分 | CPUのZIP生成。28 calls構成への優位は未確認 |
| [Anytime Patch](https://www.kaggle.com/code/leoprovorov/single-agent-anytime-patch) | 10/14 | 8回目までの編集、読解範囲と出力の制限、探索中の思考の短縮 | 別構成の履歴分析から作った案。現行promptの改善実測なし |
| [Budget-Fit Agent w/ Bounded Rescue](https://www.kaggle.com/code/lynnsakurai/gemma-4-budget-fit-agent-w-bounded-rescue) | 10/15 | 読んだ文字列を編集anchorに使い、失敗時に短い一意の範囲で再試行 | 0.20は以前の再現版の記述。今回の変更の効果は未確認 |
| [Direct Code Verifier](https://www.kaggle.com/code/nihilisticneuralnet/gemma-4-developer-agent-direct-code-verifier) | 10/15 | prompt短縮とgraph tool削除を2要因の4構成にしてZIPを生成 | 4条件の作成・検証コードであり、比較結果ではない |
| [Gemma and the Shape of Doubt](https://www.kaggle.com/code/prvsiyan/gemma-and-the-shape-of-doubt) | 10/15 | 最初のtool前に課題の発火条件・要求結果・保持すべき挙動を書く | 作者はE01 0.18、E03 0.17とsubmission refを報告。各1回で因果差を示さず、過去の未採点記述も残る |

[What Took LB 0.12 → 0.24](https://www.kaggle.com/code/hitarthjain0/gemma-4-agent-what-took-lb-0-12-0-24)は主に他者の結果のまとめで、自分の配布promptは未採点と明記。さらに、引用先の現在のソースとtool構成の説明が一致しない箇所がある。タイトルの差を、このNotebookで実施した改善量として読まない。

[Walkthrough, Findings & Submission](https://www.kaggle.com/code/zhukovoleksiy/gemma-4-walkthrough-findings-submission)は10月15日にthinking有効のversion 4、wheelhouse 31へ更新。`include_thoughts`と`thinking_budget`の説明を読み直す価値があるが、本文が引用する129課題の比較は別作者・別環境の結果であり、v4自身の成功率ではない。

## 2. QLoRAは学習完走を確認、agentとしての効果は未確認

[Den Pugovkin: Offline QLoRA | Train Verify Submit](https://www.kaggle.com/code/denpugovkin/gemma-4-offline-qlora-train-verify-submit)は、学習・保存の実コードと公開実行ログが揃う。[結果JSON](../../studies/gemma4_public_updates_20261017/outputs/denpugovkin/qlora_result.json)、[要約](../../studies/gemma4_public_updates_20261017/qlora_summary.json)、[公開ログ](../../studies/gemma4_public_updates_20261017/outputs/denpugovkin/gemma-4-offline-qlora-train-verify-submit.log)を取得した。

| 項目 | 確認内容 |
| --- | --- |
| 入力 | issueと、公開参照patchの変更前側から再構成したコード断片 |
| 予測対象 | Python本体のunified diff。test patchは使わない |
| 損失 | 回答tokenだけを対象にした次token予測損失 |
| 処理単位 | 修正箇所が与えられた1編集例。探索・tool利用の履歴学習ではない |
| データ | FastAPI・Requestsの56学習例。Richの12例で評価 |
| 学習 | Unsloth bitsandbytes 4-bitの31B、LoRA rank 8、1 epoch、最大1,024 token、T4×2 |
| 実測 | 学習804.7秒。記録されたGPUピーク9.34 / 11.91 GiB |
| 評価損失 | 0.84202075 → 0.61278552 |
| 保存 | 820個のLoRA行列の検査、非ゼロのB重み、ZIP保存をログで確認 |
| 未確認 | 公式vLLMでのadapter読込、指定QAT推論モデルとの対応、tool操作、課題解決率、公式スコア |

この「Rich評価」は、正しい修正場所を参照patchから与えた編集損失である。issueだけから該当箇所を探す能力や、自律agentの解決率は測っていない。公開129課題から学習しているため、同じ129課題を未学習評価として比較することもできない。

学習checkpointは第三者配置のUnsloth版で、結果JSONも重み全体とupstream revisionを独立検証していないと明記する。Notebook内の`exp004`、`exp005`、`exp006`は**作者の実験名**であり、このリポジトリの同番号とは無関係。

**exp005との関係:** 現在の契約は外部SWE-rebench V2、実行可能な編集操作、指定QAT非量子化checkpoint、8,192 token、BF16（bfloat16形式）、公開129課題を学習に使わない比較。今回の短いQLoRAの実績は、学習・保存・損失maskの実装例として有用だが、必要メモリや完走可能性をそのまま転用できない。adapterの適用を確率差で確認してから全課題比較へ進む受け入れ条件は、契約に既に含まれている。

[Saurav Bellam: TPU T2](https://www.kaggle.com/code/sauravbellam/tpu-t2-more-lora-training-data-b2-on-the-56-res)は別の進展。TPUでGemmaを動かし、成功した履歴を学習データに変換するコードを提供する。しかし私有wheelhouseや先行T1の成功に依存し、今回その成果物・完走は確認していない。成功履歴の選別は、報酬で重みを更新する強化学習の実績とは区別する。自動生成cacheに`GRPOTrainer`等が存在することも、強化学習を行った証拠ではない。

## 3. LoRA・モデル・実行環境の更新

### LoRA無効化の疑いへの主催者回答

[10月15日の報告と回答](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/749528)では、サンプルの1層のadapterにランダム重みを入れてもgreedy出力が同じだという報告に、Ryan Holbrookが「adapterは適用されている」と返信した。主催者の説明は、出力tokenの確率が飽和していると小さなlogprob差でも無視できない変化になり、サンプルは60層中1層だけである、というもの。採点側も同じpatched vLLM 0.19.1 wheelhouseを使うと述べている。

これは主催者の回答を確認したという事実であり、こちらで全adapterの動作を再現検証したという意味ではない。古い9月の無効化報告と、10月15日の回答を区別する。同一の文字列を生成したことだけで無効化と判断せず、固定入力・同一設定で確率分布を比較する。

[Question about LoRA](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/749191)では、CUDA graph用メモリを見積もらず起動時にメモリ不足になる例を参加者が報告。主催者は10月15日、`VLLM_MEMORY_PROFILER_ESTIMATE_CUDAGRAPHS=1`をstarter同様に設定することを案内し、rank 64までの採点成功を報告している。一方、設定後のKV cache容量や長い入力の待機問題、時間超過の報告もある。特定のrankや層数だけを変えれば解消する、と一般化しない。

### 小型モデルは公式対応、混在は不可

[10月11日の公式告知と追記](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/748287)で、31Bに加えて12B・E4B・E2Bの`it-qat-w4a16-ct`版が対応。全agent・subagentは1つの同じ基盤モデルを共有し、異なるadapterを付けることは可能。主催者はL4×4と時間制約は同じと回答している。

12Bには`Gemma4ForCausalLM`を指定するoverrideが必要で、vision重み読込の修正も10月12日に告知された。[別のDiscussion](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/749259)には10月14–15日の12B提出例外が残る。一方、公式告知の10月16日コメントには、Python 3.12.13・wheelhouse V31で12Bの起動と1回のcompletionが成功した報告がある。これらから「利用可能」と「任意の提出が完走する」を分けて扱う。

主催者が案として挙げる`ParallelAgent`にも、現在のADK版でtool呼出しに問題があるという指摘と、ADK v2への移行はリスクが高いという返信がある。小型化すれば並列構成がそのまま動くとは扱わない。

### 新しいNotebookのPythonと公式wheelhouseが合わない場合がある

[Python 3.13 / torch 2.11の報告](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/749505)では、9個のwheelがPython 3.12専用でstarterのinstallが失敗。主催者は10月15日、Python 3.12に固定された公式Getting Startedを直接forkする方法を案内した。

前節のQLoRA学習はPython 3.13・torch 2.11を使う別の学習構成であり、公式vLLM一式を動かした成功例ではない。**学習ライブラリの成功と公式推論環境の互換性を混ぜない**ことが重要。

## 4. グラフ・検索の公開分析は評価対象を確認する

修正箇所検索を測るNotebookが増えている。入力はissue、出力はファイルや関数の候補順位、評価ラベルは参照patchの変更箇所。これはagentによる最終修正の解決率とは異なる。

[BM25 retrieval audit](https://www.kaggle.com/code/monishmagesh/bm25-retrieval-audit-gemma4)は、単語頻度を使うBM25検索についてHit@5 45.0%、Hit@10 51.9%を記述し、埋め込み側0%との比較を掲げている。Hit@5は上位5候補に参照修正ファイルが含まれる割合を意味する。

BM25は、issueに含まれる単語がコード中に現れるか、どれほど珍しい単語かなどで候補を順位付けする方法。Notebookではgraphのnode（関数・クラスなど）のsource textを検索し、上位5 nodeのどれかが参照patchの修正ファイルに対応すればHit@5の成功とする。**45%は課題を修正してtestに合格した割合でも、Public LBでもない。** 記載の45.0%・51.9%は作者の報告値で、今回独立に再実行してはいない。

追加のコード確認で、埋め込み側には次の3点がある。

1. **保存形式を読み違え、検索前のエラーに相当する条件を不正解にしている。** NPZはnode名ごとに256次元vectorを保存する辞書。ローカルの`requests_7205`で、732 node・732個のvector・各vector形状`(256,)`を確認した。一方、比較コードは`vecs = emb[keys[0]]`で最初の1 vectorだけを取り、`len(node_names) != len(vecs)`なら`False, False`を返す。この例では732と256を比較して終了し、検索を一度も行わず失敗に数える。[入力形式確認とSHA](../../studies/gemma4_public_updates_20261017/bm25_input_format_check.json)。全129課題を再実行した証拠ではないが、0%を検索品質として解釈できない具体的な不備である。
2. **条件を通過しても、検索したい内容のvectorを使わない。** `all_mean = np.mean(vecs, axis=0)`を比較先にしており、issueも関数名も引数にない。同じrepoなら課題が変わってもqueryを変える処理がない。対して[公式HARNESS_README](../../data/raw/HARNESS_README.md)の`search_similar_code`は、例えば`get_netrc_auth`のような関数・クラス・module名を保存済みnodeのキーや末尾名に対応付け、そのvectorと他nodeのvectorのcosine similarityを計算する。自由な自然言語をその場でvectorへ変換するtoolではない。
3. **正解ファイルを検索対象の絞り込みに使っている。** `matched = next((gf for gf in gold_files ...), None)`により、参照patchに載っているファイルだけを`file_vecs`へ入れてから順位付けする。検索候補を作る段階で採点用の正解を参照しているため、この分岐も独立した検索評価にならない。形状の不備だけ直しても、公平な比較は成立しない。

したがって、このNotebookから言えるのは「BM25による修正場所検索を試すコードと報告値がある」までで、**公式検索0% → BM25 45%という改善幅は確認できない。** BM25が無効だという結論でもない。

再比較する場合は、まず候補node・test除外・nodeからpathへの対応・Hit@5の採点単位を揃え、正解patchは採点時だけ参照する。公式toolには正解を見ずにissueから得たsymbolを渡し、symbolが得られない課題は分けて数える。BM25と公式toolは入力形式が異なるので、入力生成手順も含めた比較として記録する。さらに同じagentの他設定を固定して修正の解決率を測らない限り、検索Hit@5からLBの上昇は推定できない。

- [Ian Jones: localization reproduction](https://www.kaggle.com/code/ianaldenjones/gemma-agent-localization-repro)はBM25、traceback、test、graph、変更履歴などの比較コードを公開。モデルを使う処理と汚染対照は再実行対象外と明記する。
- [Fatayo Michael: code graph audit](https://www.kaggle.com/code/fatayomichael/gemma4-code-graph-audit-and-localization-benchmark)は非同期関数の欠落、抽象構文木からのgraph修復、検索順位の融合を扱う。取得したコードの評価対象はファイル・関数の位置で、修復agentの解決率向上は今回確認していない。
- [Where to Edit?](https://www.kaggle.com/code/muhammedidris28/where-to-edit-reproduce-every-number)は添付された論文用コードの実行入口。入力コードdatasetの全内容や出力数値を今回監査していないため、独立した成功証拠に数えない。
- [埋め込みの作成方法への質問](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/748801)は今回取得時点で主催者回答なし。任意のtext encoderを同じ256次元にすれば対応するとは仮定できない。

## 5. 評価・制限について新しく分かったこと、未回答のこと

| 情報 | 確認できた内容 | 調査上の扱い |
| --- | --- | --- |
| [12時間を全体で自由に使いたい（10/15）](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/749597) | 主催者は未完了課題を単に0とする案のPublic/Private間の不整合を懸念し、他案を検討と回答 | 時間制限が緩和されたという告知ではない。設定上限の掛け算だけで完走可否を断定しない |
| [公式queue障害の更新](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/747519) | 10/16に当初のL4 queue障害は修正済みとstaff回答。10/15にはinteractive sessionからの提出の別不具合も修正と回答 | 現在の全エラーを同じqueue障害として解釈しない。過去の自動再採点は特定障害の1回限り |
| [参照patchの環境エラー（10/14）](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/749439) | 12件中4件だけ合格という参加者報告。依存欠損や別のinstalled packageをimportする問題を列挙 | この環境の報告。129課題の固定除外率ではない |
| [公開Dockerの依存版選択（10/14）](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/749114) | 古いFastAPI課題に新しいStarletteが選ばれる報告 | 主催者回答なし。公式採点側も同じと断定しない |
| [指定test以外の回帰（10/17）](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/750175) | 指定7 testに合格するが既存test 2件を壊すpatchを報告 | 主催者回答なし。`resolved=True`を全回帰テスト合格と言い換えない |
| [外部モデルの生成履歴による学習（10/15）](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/749585) | Claude/GPTの履歴を学習に使うことについて質問、参加者コメント1件 | 主催者の許可回答ではなく、provider規約の適法性もこのスレッドだけでは決められない |
| [上位agentのreplay公開（10/16）](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/749953) | 主催者はhidden test内容も公開されるため本コンペでは困難と回答 | 上位履歴datasetの提供を前提に教師データ計画を立てない |

[Task Soundness, Serving and Evaluation](https://www.kaggle.com/code/dmitriigluzdov/gemma-4-task-soundness-serving-and-evaluation)が用いる114/129という有効課題数も、その作者の環境での対照結果である。当リポジトリの評価分母を変更する根拠にはしない。別環境の成功率を比較するときは、課題、分母、参照解・空パッチの結果、採点版を揃える必要がある。

## 現在の実験にどう関係するか

- **exp004:** 編集制御が実行され、失敗した置換が解消し、その結果として解決数が増えたかを現在の契約の2条件で確認する。追加tool未使用やpath誤りのある外部比較を、局所編集方式への反証として扱わない。正の案内は[README](../../experiments/exp004_budget_control_local_edit/README.md)・[result.md](../../experiments/exp004_budget_control_local_edit/result.md)。
- **exp005:** 外部データ・教師の再実行・指定checkpoint・adapter確率差の確認を維持する。公開QLoRAは実装参照として有用だが、損失低下から自律修正の成功は予測しない。正の案内は[README](../../experiments/exp005_external_rebench_edit_sft/README.md)・[result.md](../../experiments/exp005_external_rebench_edit_sft/result.md)。
- **小型モデル・検索・prompt変更:** 今回の情報は検討根拠として保存する。承認済み比較を追加の探索で先送りせず、モデル変更や新たな比較の実験化は別の判断にする。バックログは変更していない。

## 再現性と取得の限界

公開スコアの多くはNotebook本文にある作者報告または他者引用で、今回Kaggleの全評価履歴と独立照合していない。versionとsubmission refのある報告も、作者の記録として帰属を明示した。同じZIPの0.06–0.12という差も、実行日時や採点環境変更を含むため、純粋なsampling変動の推定値ではない。

Notebook outputは最新公開refから取得した。バイト列のSHAは保存したが、versionを固定した取得ではないため、後日の最新版と一致する保証はない。10月14日の[強化学習調査](gemma4-public-reinforcement-learning_20261014.md)の履歴は維持し、今回のQLoRA実学習という進展を別証拠として追加した。今回の18件に報酬から重みを更新して解決率を改善した実績は確認できなかったが、全公開資料に存在しないという結論ではない。

- [収集コード](../../studies/gemma4_public_updates_20261017/collect_sources.py)、[読み取り用抽出コード](../../studies/gemma4_public_updates_20261017/inspect_sources.py)、[証拠集計コード](../../studies/gemma4_public_updates_20261017/summarize_evidence.py)
- [Notebook・Discussion一覧](../../studies/gemma4_public_updates_20261017/listings.json)、[取得範囲とSHA](../../studies/gemma4_public_updates_20261017/coverage.json)
- [公開Notebook索引](../notebooks/README.md)、[Discussion索引](../discussions/README.md)
