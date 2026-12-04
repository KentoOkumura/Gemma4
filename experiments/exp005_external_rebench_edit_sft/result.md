# exp005_external_rebench_edit_sft 結果

## 仮説

外部の実課題の編集操作を学習すると、親の推論条件を固定したまま、学習に使わないリポジトリの課題を解ける数が増えるか。

## 実行証拠

11月8日に公開129件と外部38件の両条件の初回評価が揃った。[全167課題の集計](artifacts/adapter_partitions_20261107/aggregate.json)・[11月28日の判断](#ユーザー判断)。以下の日付付きの途中経過は当時の記録。

- 2026-11-08T11:33:33.324740+09:00 保存済み対照167結果を再利用し、v13 adapterあり167課題を5分割して順次実行。継続処理=awaiting_review。comparison_001 v1=saved、comparison_002 v1=saved、comparison_003 v1=saved、comparison_004 v1=saved、comparison_005 v1=saved。旧比較v3のユーザー取消をversion指定APIで確認済み。対照の全167 result.jsonのSHA・課題集合・推論採点条件を照合。旧trace等の全ファイル内容を今回再検証したものではない。各Notebookは12時間上限と既存の保存余裕を使い、quota残量で期限を短縮しない。定期automationはPAUSED。採否判断は未了。[分割評価の実行証拠](artifacts/adapter_partitions_20261107/execution.json)

- 2026-11-08T11:21:09.981606+09:00 保存済み135/167課題の結果SHAと対照を照合。同じ課題でbase=53件、v13 adapter=4件解決。公開104件中82件で課題別8分timeout。005=RUNNING、ログ上31/32件終了。全体未完了、原因・採否は未確定。[分割評価の途中確認](artifacts/adapter_partitions_20261107/progress_20261108.json)

- 2026-11-08T11:19:41.562977+09:00 保存済み135/167課題の結果SHAと対照を照合。同じ課題でbase=53件、v13 adapter=4件解決。outcome={'unresolved': 3, 'timeout': 82, 'budget_exhausted': 7, 'empty_patch': 8, None: 31, 'resolved': 4}。全体未完了、原因・採否は未確定。[分割評価の途中確認](artifacts/adapter_partitions_20261107/progress_20261108.json)

- 2026-11-08T07:02:36.715969+09:00 保存済み対照167結果を再利用し、v13 adapterあり167課題を5分割して順次実行。継続処理=running。comparison_001 v1=saved、comparison_002 v1=saved、comparison_003 v1=saved、comparison_004 v1=saved、comparison_005 v1=submitted。旧比較v3のユーザー取消をversion指定APIで確認済み。対照の全167 result.jsonのSHA・課題集合・推論採点条件を照合。旧trace等の全ファイル内容を今回再検証したものではない。各Notebookは12時間上限と既存の保存余裕を使い、quota残量で期限を短縮しない。定期automationはPAUSED。採否判断は未了。[分割評価の実行証拠](artifacts/adapter_partitions_20261107/execution.json)

- 2026-11-08T02:00:16.194015+09:00 保存済み対照167結果を再利用し、v13 adapterあり167課題を5分割して順次実行。継続処理=running。comparison_001 v1=saved、comparison_002 v1=saved、comparison_003 v1=saved、comparison_004 v1=submitted、comparison_005 v1=pending。旧比較v3のユーザー取消をversion指定APIで確認済み。対照の全167 result.jsonのSHA・課題集合・推論採点条件を照合。旧trace等の全ファイル内容を今回再検証したものではない。各Notebookは12時間上限と既存の保存余裕を使い、quota残量で期限を短縮しない。定期automationはPAUSED。採否判断は未了。[分割評価の実行証拠](artifacts/adapter_partitions_20261107/execution.json)

- 2026-11-07T21:03:53.445936+09:00 保存済み対照167結果を再利用し、v13 adapterあり167課題を5分割して順次実行。継続処理=running。comparison_001 v1=saved、comparison_002 v1=saved、comparison_003 v1=submitted、comparison_004 v1=pending、comparison_005 v1=pending。旧比較v3のユーザー取消をversion指定APIで確認済み。対照の全167 result.jsonのSHA・課題集合・推論採点条件を照合。旧trace等の全ファイル内容を今回再検証したものではない。各Notebookは12時間上限と既存の保存余裕を使い、quota残量で期限を短縮しない。定期automationはPAUSED。採否判断は未了。[分割評価の実行証拠](artifacts/adapter_partitions_20261107/execution.json)

- 2026-11-07T16:01:14.947782+09:00 保存済み対照167結果を再利用し、v13 adapterあり167課題を5分割して順次実行。継続処理=running。comparison_001 v1=saved、comparison_002 v1=submitted、comparison_003 v1=pending、comparison_004 v1=pending、comparison_005 v1=pending。旧比較v3のユーザー取消をversion指定APIで確認済み。対照の全167 result.jsonのSHA・課題集合・推論採点条件を照合。旧trace等の全ファイル内容を今回再検証したものではない。各Notebookは12時間上限と既存の保存余裕を使い、quota残量で期限を短縮しない。定期automationはPAUSED。採否判断は未了。[分割評価の実行証拠](artifacts/adapter_partitions_20261107/execution.json)

- 2026-11-07T11:14:22.483386+09:00 保存済み対照167結果を再利用し、v13 adapterあり167課題を5分割して順次実行。継続処理=running。comparison_001 v1=submitted、comparison_002 v1=pending、comparison_003 v1=pending、comparison_004 v1=pending、comparison_005 v1=pending。旧比較v3のユーザー取消をversion指定APIで確認済み。対照の全167 result.jsonのSHA・課題集合・推論採点条件を照合。旧trace等の全ファイル内容を今回再検証したものではない。各Notebookは12時間上限と既存の保存余裕を使い、quota残量で期限を短縮しない。定期automationはPAUSED。採否判断は未了。[分割評価の実行証拠](artifacts/adapter_partitions_20261107/execution.json)

- 2026-11-07T11:08:03.136810+09:00 保存済み対照167結果を再利用し、v13 adapterあり167課題を5分割して順次実行。継続処理=attention_required。comparison_001 v1=dispatch_requires_inspection、comparison_002 v1=pending、comparison_003 v1=pending、comparison_004 v1=pending、comparison_005 v1=pending。旧比較v3のユーザー取消をversion指定APIで確認済み。対照の全167 result.jsonのSHA・課題集合・推論採点条件を照合。旧trace等の全ファイル内容を今回再検証したものではない。各Notebookは12時間上限と既存の保存余裕を使い、quota残量で期限を短縮しない。定期automationはPAUSED。採否判断は未了。[分割評価の実行証拠](artifacts/adapter_partitions_20261107/execution.json)

- 2026-11-07T10:30:19.066584+09:00 比較v3はRUNNING。入力SHA照合・v13の128ステップ・L4×4・adapterによる出力確率の変化を確認し、base条件の開始ログあり。10:27と10:30のログは同一。課題別完了件数・正解数はログに出ず、v3公開出力もないため未確認であり、停止確定とはしない。ensurepip警告の識別子数を課題件数へ換算しない。ローカル観測処理のGPU項目名を修正し、Ruff検査と観測・記録を正常終了。[詳細](artifacts/comparison_v13_20261107/progress_20261107T103019.json)。 [v13 adapter比較の実行証拠](artifacts/comparison_v13_20261107/run.json)

- 2026-11-07T10:30:19.066584+09:00 保存済みtrain v13 adapterを使う比較inference v3を2026-11-07T09:35:12.722801+09:00に1回push。version指定状態=RUNNING、最新起動段階=comparison_variant_started、入力検証確認=True、出力確率へのadapter適用確認=True。公開129・外部38課題を各条件で新規生成する。課題別結果・比較効果は引き続き確認する。 [v13 adapter比較の実行証拠](artifacts/comparison_v13_20261107/run.json)

- 2026-11-07T09:37:06.046935+09:00 保存済みtrain v13 adapterを使う比較inference v3を2026-11-07T09:35:12.722801+09:00に1回push。version指定状態=RUNNING、最新起動段階=None、入力検証確認=False、出力確率へのadapter適用確認=False。公開129・外部38課題を各条件で新規生成する。課題別結果・比較効果は引き続き確認する。 [v13 adapter比較の実行証拠](artifacts/comparison_v13_20261107/run.json)

- 2026-11-07T09:35:54.715517+09:00 保存済みtrain v13 adapterを使う比較inference v3を2026-11-07T09:35:12.722801+09:00に1回push。version指定状態=RUNNING、最新起動段階=None、入力検証確認=False、出力確率へのadapter適用確認=False。公開129・外部38課題を各条件で新規生成する。課題別結果・比較効果は引き続き確認する。 [v13 adapter比較の実行証拠](artifacts/comparison_v13_20261107/run.json)

- 2026-11-07T09:35:07.041413+09:00 v13 adapter比較の送信前確認: L4×4・private・internet/TPU無効・コンペ接続あり。GPU quota残量=45.00h、refreshAt=2026-11-14T00:00:00（API表記）、公式倍率2。quotaを期限に換算せず12時間上限を使用。adapter有無2条件・model/config各1・固定評価集合1組・交差検証なし・追加学習/対照再学習/booster 0。公開129・外部確認38課題を両条件で新規生成する。既存契約の条件成立時のみ最大3反復。入力manifestと評価課題一覧を照合済み。定期automationはPAUSED。 [v13 adapter比較の実行証拠](artifacts/comparison_v13_20261107/run.json)

- 2026-11-03T20:20:23.489738+09:00 学習v13のCOMPLETEと保存出力を確認。修復済み教師2,148例（train 2,047・dev 101）の全行検証記録とmanifest SHAが一致し、現在の編集だけを損失対象に固定ベースから128 steps・1 epochを完了。step 2の正の学習率・有限非ゼロ勾配・parameter変化、128件の有限損失を確認。Kaggle実行内の最終adapter全tensorの有限値・保存/再読込一致を保存証拠で確認し、adapter manifest・契約・設定SHAを照合。checkpoint-128の進捗と必要ファイル公開も確認。重み本文はローカル未取得で、checkpoint重み全内容の再検証はしていない。quotaに依存しない12時間期限を照合済み。新adapterの比較評価・採否判断は未了。 [v13学習完了の証拠](artifacts/retraining_20261103/v13/completion.json)

- 2026-11-03T20:15:17.720386+09:00 学習v13を2026-11-03T09:46:11.514051+09:00に1回push。Kaggle状態=COMPLETE。quotaで期限を短縮せず12時間を設定。修復後教師の実機検証=True、通常学習率での更新証拠=True。学習完了・最終adapterは未検証。 [v13実行証拠](artifacts/retraining_20261103/v13/run.json)

- 2026-11-03T09:47:26.805409+09:00 学習v13を2026-11-03T09:46:11.514051+09:00に1回push。Kaggle状態=RUNNING。quotaで期限を短縮せず12時間を設定。修復後教師の実機検証=False、通常学習率での更新証拠=False。学習完了・最終adapterは未検証。 [v13実行証拠](artifacts/retraining_20261103/v13/run.json)

- 2026-11-03T09:46:15.336163+09:00 学習v13を2026-11-03T09:46:11.514051+09:00に1回push。Kaggle状態=unobserved。quotaで期限を短縮せず12時間を設定。修復後教師の実機検証=False、通常学習率での更新証拠=False。学習完了・最終adapterは未検証。 [v13実行証拠](artifacts/retraining_20261103/v13/run.json)

- 2026-11-03T09:44:12.555132+09:00 学習v13を1回実行する承認を確認。新規1条件・model/config各1・固定train/dev分割（交差検証なし）・booster 0・対照再学習なし。L4×4・private・internet/TPU無効。GPU残量=0.28h、refreshAt=2026-11-07T00:00:00（API表記）、消費倍率2を記録するが期限に換算しない。期限12時間・保存余裕10分。教師2,047例・dev101例を固定ベースから学習する。v12の取消・学習checkpointなしと、修復済み教師v2の保存証拠を再照合済み。 [v13実行証拠](artifacts/retraining_20261103/v13/run.json)

- 2026-11-03T09:38:57.673018+09:00 ユーザー指摘に基づき、週のGPU quotaをジョブ期限へ換算する誤りを修正。quota残量や消費倍率で期限を短縮せず、Notebook開始から12時間と保存余裕10分を使用する。古い短縮値が設定に残っていても学習Notebookは参照しない。入力・学習条件は維持。実験テスト837件と検査・送信内容の検証を通過。v12のKaggle状態=CANCEL_ACKNOWLEDGED、最後はモデルハッシュ検証で学習更新・保存出力は未確認。この作業からcancelは実行していない。学習ステップ後の期限判定より前であり、取消原因は未確定。送信済みv12には修正を適用できない。修正版は未push。 [期限処理の修正とv12の確認](artifacts/retraining_20261103/deadline_correction/assessment.json)

- 2026-11-03T09:12:32.112160+09:00 再学習v12を2026-11-03T08:57:49.052136+09:00に1回push。Kaggle状態=CANCEL_ACKNOWLEDGED。修復済み教師の実機照合=False、lossログ=False。学習全体と最終adapterは未検証。 [再学習の実行証拠](artifacts/retraining_20261103/run.json)

- 2026-11-03T09:00:25.179926+09:00 再学習v12を2026-11-03T08:57:49.052136+09:00に1回push。Kaggle状態=RUNNING。修復済み教師の実機照合=False、lossログ=False。学習全体と最終adapterは未検証。 [再学習の実行証拠](artifacts/retraining_20261103/run.json)

- 2026-11-03T08:59:06.962177+09:00 再学習v12を2026-11-03T08:57:49.052136+09:00に1回push。Kaggle状態=RUNNING。修復済み教師の実機照合=False、lossログ=False。学習全体と最終adapterは未検証。 [再学習の実行証拠](artifacts/retraining_20261103/run.json)

- 2026-11-03T08:57:57.967156+09:00 再学習v12を2026-11-03T08:57:49.052136+09:00に1回push。Kaggle状態=unobserved。修復済み教師の実機照合=False、lossログ=False。学習全体と最終adapterは未検証。 [再学習の実行証拠](artifacts/retraining_20261103/run.json)

- 2026-11-03T08:57:40.740745+09:00 修復済み教師による再学習v12の送信前確認。新規1条件・model/config各1、固定train/dev分割、booster 0、対照再学習なし。L4×4・private・internet/TPU無効・コンペ接続あり。GPU残量0.70h、refreshAt=2026-11-07T00:00:00（API表記）、公式倍率2。実行期限上限1260.0秒、保存余裕10分。学習2,047例・dev101例を維持し、旧adapter・checkpointを使わず固定ベースから開始する。 [再学習の実行証拠](artifacts/retraining_20261103/run.json)

- 2026-11-02T23:31:23.939029+09:00 Kaggle CPUで教師2,148例（train 2,047・dev 101）の再構築・全件検証を完了。元入力23ファイル、再構築後26ファイルをSHA照合し、全行の再読込と現在の編集だけのlabelsを検証。課題・repo・分割・順序・問題文・履歴・編集内容を保持し、除外0。学習対象tokenは6,664,447から584,096へ修正。元出力を保持し、再学習・比較は未実施。 [教師2,148例の再構築・全件検証](artifacts/corpus_repair_20261102/assessment.json)

- 2026-11-02T23:21:39.786933+09:00 再構築用corpus_repair v1はtokenizer入力のFileNotFoundErrorでERROR。Dataset内の平坦なファイル名を階層パスとして読んだ実装不備で、教師処理前に停止した。元の教師2,148例は保持。既存の検証済み読込処理へ統一し、8ファイルのSHA・実tokenizerの12ケース・保存済み5例・test-exp 824件・check-exp・strict validate-exp・Notebook変換とv2送信パッケージを検証。Kaggle全件再構築・検証は未完了。同じ対象の追加retryは別途承認というユーザー指定に従い、v2の追加pushだけ承認待ち。 [失敗原因と修正版の検証](artifacts/corpus_repair_20261102/v2-prepared-assessment.json)

- 2026-11-02T22:16:56.227667+09:00 最後のassistantメッセージを構造で特定し、現在の編集だけを損失対象とするよう修正。空thoughtも現在の編集直前へ置く。編集対象・token境界・template SHAを保存し、学習前に実テンプレートで再照合、旧形式の入力を拒否する。現在のdata/train Notebookへ同期し、元ソースを保存した。check-exp・test-exp 802件、固定tokenizer 0.23.1の12ケース、旧5例の拒否を確認。保存済み全教師の修復・検証と再学習は未実施。追加pushなし。 [損失対象の修復証拠](artifacts/edit_supervision_repair_20261102/assessment.json)

- 2026-11-02T21:54:12.971903+09:00 比較v2の共通46課題・92 traceのSHA照合と教師範囲の調査を完了。実テンプレートの連続tool callに対して、最後の編集だけでなく読み取り・応答・過去の編集にも損失が掛かる不具合を再現。固定学習入力v1の先頭5例（同一課題）でも確認した。全教師の検査と悪化への寄与の測定は未実施。修復・再学習を優先し、v11の残り比較は再開しない。コード修正・追加pushなし。実験と仮説の判断は保留。 [原因調査](../../docs/surveys/exp005-adapter-loss-mask_20261102.md)

- 2026-11-02T21:25:35.377100+09:00 比較inference v2のCOMPLETEを確認。時間上限前に途中保存して正常終了し、比較全体は未完了。元147結果のSHA一致、新規66結果、累計213/334、残り121件を確認。同じ公開46課題ではadapterなし19件・あり2件解決。adapter条件は時間上限28件、その他のagent上限等7件。未着手を失敗へ加算せず、全体の採否判断は保留。小さな証拠430ファイルのSHAと、manifest宣言3356ファイルの存在を照合。新出力の全ファイル内容検証は未実施。追加pushなし。 [比較v2の終了確認](artifacts/comparison_v2_completion_20261102.json)

- 2026-11-01T10:05:33.363854+09:00 v1保存出力2,111ファイルをKaggle CPUで全検証・保存し、元147結果のSHA完全一致と公開出力を確認。固定train v11 adapterと比較条件を維持し、2026-11-01T09:51:40.538042+09:00に比較inference v2を1回push。現在=running、実機での147件継承確認=True。 [保存検証と再開の証拠](artifacts/comparison_resume_20261101.json)

- 2026-11-01T09:53:12.214829+09:00 v1保存出力2,111ファイルをKaggle CPUで全検証・保存し、元147結果のSHA完全一致と公開出力を確認。固定train v11 adapterと比較条件を維持し、2026-11-01T09:51:40.538042+09:00に比較inference v2を1回push。現在=running、実機での147件継承確認=False。 [保存検証と再開の証拠](artifacts/comparison_resume_20261101.json)

- 2026-11-01T09:42:15.186367+09:00 CPU保存検証v1は取得前のホスト検査でERROR。こちらのallowlistがKaggle APIのwww.kaggleusercontent.comを誤って拒否した。ホスト対応と回帰テストを修正し、CPU検証v2の送信内容を検証済み。元147結果は保持。比較inference v2は未送信。 [保存検証と再開の証拠](artifacts/comparison_resume_20261101.json)

- 2026-11-01T09:35:41.150315+09:00 承認された非公開カタログDatasetのreadyを確認し、CPU保存検証v1を1回push。現在=running。検証対象はv1保存出力2,111ファイル、継承対象147結果。比較v2は未送信。 [保存検証と再開の証拠](artifacts/comparison_resume_20261101.json)

- 2026-11-01T09:21:06.957900+09:00 比較inference v1は期限前の途中保存後、vLLMログを同じパスへcopy2したSameFileErrorでERROR。終了処理でログを別ファイルへ退避し、公式stopによる削除後に戻してmanifestを更新するよう修正。adapter未着手を0件解決・退行と表示する集計も修正。baseは公開129課題中55件解決、外部18課題中5件解決。adapter条件は未着手だが、固定v11 adapterの入力照合と出力確率への適用は確認済み。小さな証拠296ファイルのSHA一致を確認したが、保存全2,108ファイルの検証は未了。末尾のpaired_results.jsonは保存checksumに未反映。check-exp・test-exp 743件・strict validation通過。学習・生成・採点条件は維持。追加pushなし、automationはPAUSED。 [失敗と修正の証拠](artifacts/comparison_failure_20261101.json)

- 2026-11-01T09:11:54.581814+09:00 train v11の最終adapterを使う比較inference v1を2026-10-31T12:55:21.964141+09:00に1回push。version指定状態=ERROR、最新起動段階=test_started。公開129課題・外部確認38課題をadapterなし/ありで新規生成し、同じ採点条件で比較する。実際のadapter適用と解決数の比較結果は引き続き確認する。 [比較実行証拠](artifacts/comparison_run_20261031.json)

- 2026-10-31T12:56:14.671408+09:00 train v11の最終adapterを使う比較inference v1を2026-10-31T12:55:21.964141+09:00に1回push。version指定状態=QUEUED、最新起動段階=None。公開129課題・外部確認38課題をadapterなし/ありで新規生成し、同じ採点条件で比較する。実際のadapter適用と解決数の比較結果は引き続き確認する。 [比較実行証拠](artifacts/comparison_run_20261031.json)

- 2026-10-31T12:29:01.903655+09:00 学習v11のCOMPLETEと保存出力を検証。保存済み95 stepsの損失履歴が一致し、step 96の正の学習率・有限非ゼロ勾配・parameter変化を確認。残り33更新で総128 steps・1 epochに到達した。128件の損失は有限、8,192 tokenの逆伝播、最終adapterの有限値・保存/再読込によるtensor完全一致・manifest SHA照合をKaggle上で確認済み。重みはローカル取得していない。学習工程の成立であり、推論比較と採否判断は未了。 [完了証拠](artifacts/training_completion_20261031.json)

- 2026-10-31T10:21:49.195253+09:00 v10はcheckpoint入力パスの誤りで更新前にERROR。保存済み95 stepsは保持。manifest/receipt SHAと全26ファイルの照合で実際の入力先を検出し、固定aliasを作る起動処理へ修正。学習source/教師/モデル/optimizer/scheduler等は維持。v11を2026-10-31T09:54:55.994901+09:00に1回push、最新状態=RUNNING。全26ファイルと再開位置の入力照合=True。入力検証と実際のcheckpoint復元・step 96以降の更新は区別して確認する。 [修正証拠](artifacts/training_resume_input_repair_20261031/prepared.json)・[v11実行証拠](artifacts/training_v11_run_20261030.json)

- 2026-10-31T10:21:45.212272+09:00 学習v11を2026-10-31T09:54:55.994901+09:00に1回push。version指定状態=RUNNING、依存版/SHA/import確認=True、CPU/CUDA画像演算=True、Gemma4 class import=True、tokenizer照合=True、lossログ=False。 [実行証拠](artifacts/training_v11_run_20261030.json)

- 2026-10-31T09:58:03.224256+09:00 v10はcheckpoint入力パスの誤りで更新前にERROR。保存済み95 stepsは保持。manifest/receipt SHAと全26ファイルの照合で実際の入力先を検出し、固定aliasを作る起動処理へ修正。学習source/教師/モデル/optimizer/scheduler等は維持。v11を2026-10-31T09:54:55.994901+09:00に1回push、最新状態=RUNNING。全26ファイルと再開位置の入力照合=True。入力検証と実際のcheckpoint復元・step 96以降の更新は区別して確認する。 [修正証拠](artifacts/training_resume_input_repair_20261031/prepared.json)・[v11実行証拠](artifacts/training_v11_run_20261030.json)

- 2026-10-31T09:58:00.704088+09:00 学習v11を2026-10-31T09:54:55.994901+09:00に1回push。version指定状態=RUNNING、依存版/SHA/import確認=False、CPU/CUDA画像演算=False、Gemma4 class import=False、tokenizer照合=False、lossログ=False。 [実行証拠](artifacts/training_v11_run_20261030.json)

- 2026-10-31T09:56:35.130091+09:00 v10はcheckpoint入力パスの誤りで更新前にERROR。保存済み95 stepsは保持。manifest/receipt SHAと全26ファイルの照合で実際の入力先を検出し、固定aliasを作る起動処理へ修正。学習source/教師/モデル/optimizer/scheduler等は維持。v11を2026-10-31T09:54:55.994901+09:00に1回push、最新状態=RUNNING。全26ファイルと再開位置の入力照合=True。入力検証と実際のcheckpoint復元・step 96以降の更新は区別して確認する。 [修正証拠](artifacts/training_resume_input_repair_20261031/prepared.json)・[v11実行証拠](artifacts/training_v11_run_20261030.json)

- 2026-10-31T09:56:32.402798+09:00 学習v11を2026-10-31T09:54:55.994901+09:00に1回push。version指定状態=RUNNING、依存版/SHA/import確認=False、CPU/CUDA画像演算=False、Gemma4 class import=False、tokenizer照合=False、lossログ=False。 [実行証拠](artifacts/training_v11_run_20261030.json)

- 2026-10-31T09:53:07.802059+09:00 学習v10を2026-10-31T09:04:38.704325+09:00に1回push。version指定状態=ERROR、依存版/SHA/import確認=True、CPU/CUDA画像演算=True、Gemma4 class import=True、tokenizer照合=True、lossログ=False。 [実行証拠](artifacts/training_v10_run_20261030.json)

- 2026-10-31T09:51:11.845745+09:00 学習v10を2026-10-31T09:04:38.704325+09:00に1回push。version指定状態=ERROR、依存版/SHA/import確認=True、CPU/CUDA画像演算=True、Gemma4 class import=True、tokenizer照合=True、lossログ=False。 [実行証拠](artifacts/training_v10_run_20261030.json)

- 2026-10-31T09:04:38.704325+09:00 GPU枠の回復後、学習v10を1回push。検証済みcheckpoint-95から残り33/128 optimizer stepsを同条件で継続する設定。新規条件の追加なし、model/config各1・固定train/dev分割1回（CVなし）、booster 0、対照再学習なし。L4×4、GPU残量45.00h、公式倍率2。保存状態の実際の復元とstep 96以降の更新はログで確認する。 最新照合=2026-10-31T09:09:32.073230+09:00、Kaggle状態=QUEUED。 [再開前確認](artifacts/training_v10_preflight_20261030.json)・[v10実行証拠](artifacts/training_v10_run_20261030.json)

- 2026-10-31T09:10:54.677258+09:00 学習v10を2026-10-31T09:04:38.704325+09:00に1回push。version指定状態=QUEUED、依存版/SHA/import確認=False、CPU/CUDA画像演算=False、Gemma4 class import=False、tokenizer照合=False、lossログ=False。 [実行証拠](artifacts/training_v10_run_20261030.json)

- 2026-10-31T09:04:38.704325+09:00 GPU枠の回復後、学習v10を1回push。検証済みcheckpoint-95から残り33/128 optimizer stepsを同条件で継続する設定。新規条件の追加なし、model/config各1・固定train/dev分割1回（CVなし）、booster 0、対照再学習なし。L4×4、GPU残量45.00h、公式倍率2。保存状態の実際の復元とstep 96以降の更新はログで確認する。 [再開前確認](artifacts/training_v10_preflight_20261030.json)・[v10実行証拠](artifacts/training_v10_run_20261030.json)

- 2026-10-31T09:07:27.566290+09:00 学習v10を2026-10-31T09:04:38.704325+09:00に1回push。version指定状態=unknown、依存版/SHA/import確認=False、CPU/CUDA画像演算=False、Gemma4 class import=False、tokenizer照合=False、lossログ=False。 [実行証拠](artifacts/training_v10_run_20261030.json)

- 2026-10-31T06:30:15.437594+09:00 学習v9は期限に達して95/128 optimizer stepsで途中保存し、NotebookはCOMPLETE。1 epoch完了ではない。CPU Notebook v1で全26ファイル・モデル/optimizer/学習率/各rankの乱数状態を検証済み。GPU残量は0.00h（refreshAt=2026-10-31T00:00:00、APIの時差指定なし）。残り33 stepsは保存状態から継続し、最初から学習し直さない。 [現在の証拠](artifacts/training_partial_20261031.json)

- 2026-10-31T06:17:39.197883+09:00 学習v9は期限に達して95/128 optimizer stepsで途中保存し、NotebookはCOMPLETE。1 epoch完了ではない。CPU Notebook v1で全26ファイル・モデル/optimizer/学習率/各rankの乱数状態を検証済み。GPU残量は0.00h（refreshAt=2026-10-31T00:00:00、APIの時差指定なし）。残り33 stepsは保存状態から継続し、最初から学習し直さない。 [現在の証拠](artifacts/training_partial_20261031.json)

- 2026-10-31T05:47:39.103440+09:00 学習v9を2026-10-30T23:51:30.065108+09:00に1回push。version指定状態=RUNNING、依存版/SHA/import確認=True、CPU/CUDA画像演算=True、Gemma4 class import=True、tokenizer照合=True、lossログ=True。 [実行証拠](artifacts/training_v9_run_20261030.json)

- 2026-10-31T05:03:07.022359+09:00 学習v9を2026-10-30T23:51:30.065108+09:00に1回push。version指定状態=RUNNING、依存版/SHA/import確認=True、CPU/CUDA画像演算=True、Gemma4 class import=True、tokenizer照合=True、lossログ=True。 [実行証拠](artifacts/training_v9_run_20261030.json)

- 2026-10-31T04:02:25.084419+09:00 学習v9を2026-10-30T23:51:30.065108+09:00に1回push。version指定状態=RUNNING、依存版/SHA/import確認=True、CPU/CUDA画像演算=True、Gemma4 class import=True、tokenizer照合=True、lossログ=True。 [実行証拠](artifacts/training_v9_run_20261030.json)

- 2026-10-31T03:09:32.311758+09:00 学習v9を2026-10-30T23:51:30.065108+09:00に1回push。version指定状態=RUNNING、依存版/SHA/import確認=True、CPU/CUDA画像演算=True、Gemma4 class import=True、tokenizer照合=True、lossログ=True。 [実行証拠](artifacts/training_v9_run_20261030.json)

- 2026-10-31T02:08:59.639709+09:00 学習v9を2026-10-30T23:51:30.065108+09:00に1回push。version指定状態=RUNNING、依存版/SHA/import確認=True、CPU/CUDA画像演算=True、Gemma4 class import=True、tokenizer照合=True、lossログ=True。 [実行証拠](artifacts/training_v9_run_20261030.json)

- 2026-10-31T01:21:28.223774+09:00 学習v9を2026-10-30T23:51:30.065108+09:00に1回push。version指定状態=RUNNING、依存版/SHA/import確認=True、CPU/CUDA画像演算=True、Gemma4 class import=True、tokenizer照合=True、lossログ=True。 [実行証拠](artifacts/training_v9_run_20261030.json)

- 学習v9では画像依存の実機検証と初期評価を通過し、warmup後の正の学習率によるLoRAパラメータ更新まで確認できた。依存修復と先頭更新の検査修復は実機でも成立したが、1 epoch完了と保存adapterの検証は未了。[2026-10-31 00:32 JSTの実更新証拠](artifacts/training_v9_run_20261030.json)

- 2026-10-31T00:37:11.184650+09:00 学習v9を2026-10-30T23:51:30.065108+09:00に1回push。version指定状態=RUNNING、依存版/SHA/import確認=True、CPU/CUDA画像演算=True、Gemma4 class import=True、tokenizer照合=True、lossログ=True。 [実行証拠](artifacts/training_v9_run_20261030.json)

- 2026-10-31T00:30:25.069658+09:00 学習v9を2026-10-30T23:51:30.065108+09:00に1回push。version指定状態=RUNNING、依存版/SHA/import確認=True、CPU/CUDA画像演算=True、Gemma4 class import=True、tokenizer照合=True、lossログ=True。 [実行証拠](artifacts/training_v9_run_20261030.json)

- 2026-10-31T00:23:55.039744+09:00 学習v9を2026-10-30T23:51:30.065108+09:00に1回push。version指定状態=RUNNING、依存版/SHA/import確認=True、CPU/CUDA画像演算=True、Gemma4 class import=True、tokenizer照合=True、lossログ=False。 [実行証拠](artifacts/training_v9_run_20261030.json)

- 2026-10-31T00:17:59.563121+09:00 学習v9を2026-10-30T23:51:30.065108+09:00に1回push。version指定状態=RUNNING、依存版/SHA/import確認=True、CPU/CUDA画像演算=True、Gemma4 class import=True、tokenizer照合=True、lossログ=False。 [実行証拠](artifacts/training_v9_run_20261030.json)

- 2026-10-31T00:06:45.649127+09:00 学習v9を2026-10-30T23:51:30.065108+09:00に1回push。version指定状態=RUNNING、依存版/SHA/import確認=True、CPU/CUDA画像演算=True、Gemma4 class import=True、tokenizer照合=True、lossログ=False。 [実行証拠](artifacts/training_v9_run_20261030.json)

- 2026-10-30T23:56:32.292919+09:00 学習v9を2026-10-30T23:51:30.065108+09:00に1回push。version指定状態=RUNNING、依存版/SHA/import確認=False、CPU/CUDA画像演算=False、Gemma4 class import=False、tokenizer照合=False、lossログ=False。 [実行証拠](artifacts/training_v9_run_20261030.json)

- 2026-10-30T23:53:20.073000+09:00 学習v9を2026-10-30T23:51:30.065108+09:00に1回push。version指定状態=unknown、依存版/SHA/import確認=False、CPU/CUDA画像演算=False、Gemma4 class import=False、tokenizer照合=False、lossログ=False。 [実行証拠](artifacts/training_v9_run_20261030.json)

- 2026-10-30T23:49:59.146364+09:00 学習v8は全rankのCPU scalar通信とbuffer配置・初期評価を通過後、最初のparameter変化検査で終了。固定warmupの初回学習率0を通常更新と誤認した検査を修復。optimizer直前の学習率を保持し、先頭stepだけは有限非ゼロ勾配・parameter変化0を確認、次の正の学習率で有限非ゼロ勾配とparameter変化を必須検証する。関連116件・check-exp・strict validation通過。学習率schedule・128 optimizer steps・1 epoch・教師/モデル/保存条件を維持。 [修復証拠](artifacts/first_update_repair_20261030/prepared.json)

- 2026-10-30T23:39:50.308867+09:00 学習v8を2026-10-30T22:45:24.702741+09:00に1回push。version指定状態=ERROR、依存版/SHA/import確認=True、CPU/CUDA画像演算=True、Gemma4 class import=True、tokenizer照合=True、lossログ=False。 [実行証拠](artifacts/training_v8_run_20261030.json)

- 2026-10-30T23:01:40.860080+09:00 学習v8を2026-10-30T22:45:24.702741+09:00に1回push。version指定状態=RUNNING、依存版/SHA/import確認=True、CPU/CUDA画像演算=True、Gemma4 class import=True、tokenizer照合=True、lossログ=False。 [実行証拠](artifacts/training_v8_run_20261030.json)

- 2026-10-30T22:54:47.400579+09:00 学習v8を2026-10-30T22:45:24.702741+09:00に1回push。version指定状態=RUNNING、依存版/SHA/import確認=True、CPU/CUDA画像演算=True、Gemma4 class import=True、tokenizer照合=True、lossログ=False。 [実行証拠](artifacts/training_v8_run_20261030.json)

- 2026-10-30T22:51:14.867422+09:00 学習v8を2026-10-30T22:45:24.702741+09:00に1回push。version指定状態=RUNNING、依存版/SHA/import確認=False、CPU/CUDA画像演算=False、Gemma4 class import=False、tokenizer照合=False、lossログ=False。 [実行証拠](artifacts/training_v8_run_20261030.json)

- 2026-10-30T22:48:32.683705+09:00 学習v8を2026-10-30T22:45:24.702741+09:00に1回push。version指定状態=unknown、依存版/SHA/import確認=False、CPU/CUDA画像演算=False、Gemma4 class import=False、tokenizer照合=False、lossログ=False。 [実行証拠](artifacts/training_v8_run_20261030.json)

- 2026-10-30T22:44:23.355618+09:00 学習v7は全rankのlayer_scalar配置と初期評価を通過後、初回のgradient clippingでCPU scalarをCPU backendのない通信groupへ渡して終了。group名ではなくデバイス別backendを参照し、必要な場合だけscalarをCUDAへ移す。実際のshard groupでSUM/MAXを起動時検証する。関連97件・check-exp・strict validation通過。1 epoch/128更新/教師/モデル/勾配normとclippingの計算・閾値・parameter CPU offloadは維持。 [修復証拠](artifacts/gradient_clip_repair_20261030/prepared.json)

- 2026-10-30T22:33:56.238341+09:00 学習v7を2026-10-30T21:54:17.288290+09:00に1回push。version指定状態=ERROR、依存版/SHA/import確認=True、CPU/CUDA画像演算=True、Gemma4 class import=True、tokenizer照合=True、lossログ=False。 [実行証拠](artifacts/training_v7_run_20261030.json)

- 2026-10-30T22:04:49.384159+09:00 学習v7を2026-10-30T21:54:17.288290+09:00に1回push。version指定状態=RUNNING、依存版/SHA/import確認=True、CPU/CUDA画像演算=True、Gemma4 class import=True、tokenizer照合=True、lossログ=False。 [実行証拠](artifacts/training_v7_run_20261030.json)

- 2026-10-30T21:56:56.225084+09:00 学習v7を2026-10-30T21:54:17.288290+09:00に1回push。version指定状態=RUNNING、依存版/SHA/import確認=False、CPU/CUDA画像演算=False、Gemma4 class import=False、tokenizer照合=False、lossログ=False。 [実行証拠](artifacts/training_v7_run_20261030.json)

- 2026-10-30T21:53:20.310230+09:00 学習v6は最初のforwardでCPU上のlayer_scalarとGPU上のhidden_statesが混在し終了。固定Axolotlのstate復元後にbufferまでCPU退避する分岐を修正し、parameterだけをCPU退避する。関連78件・check-exp・strict validation通過。1 epoch/教師/モデル/学習条件は維持。 [修復証拠](artifacts/fsdp_buffer_repair_20261030/prepared.json)

- 2026-10-30T21:44:52.040674+09:00 学習v6を2026-10-30T21:22:47.894355+09:00に1回push。version指定状態=ERROR、依存版/SHA/import確認=True、CPU/CUDA画像演算=True、Gemma4 class import=True、tokenizer照合=True、lossログ=False。 [実行証拠](artifacts/training_v6_run_20261030.json)

- 2026-10-30T21:32:37.933156+09:00 学習v6を2026-10-30T21:22:47.894355+09:00に1回push。version指定状態=RUNNING、依存版/SHA/import確認=True、CPU/CUDA画像演算=True、Gemma4 class import=True、tokenizer照合=True、lossログ=False。 [実行証拠](artifacts/training_v6_run_20261030.json)

- 2026-10-30T21:30:04.503875+09:00 学習v6を2026-10-30T21:22:47.894355+09:00に1回push。version指定状態=RUNNING、依存版/SHA/import確認=True、CPU/CUDA画像演算=True、Gemma4 class import=True、tokenizer照合=True、lossログ=False。 [実行証拠](artifacts/training_v6_run_20261030.json)

- 2026-10-30T21:24:02.266367+09:00 学習v6を2026-10-30T21:22:47.894355+09:00に1回push。version指定状態=RUNNING、依存版/SHA/import確認=False、CPU/CUDA画像演算=False、Gemma4 class import=False、tokenizer照合=False、lossログ=False。 [実行証拠](artifacts/training_v6_run_20261030.json)

- 2026-10-30T21:16:45.244072+09:00 学習v5を2026-10-30T21:07:48.345162+09:00に1回push。version指定状態=ERROR、依存版/SHA/import確認=False、CPU/CUDA画像演算=False、Gemma4 class import=False、tokenizer照合=False、lossログ=False。 [v5実行証拠](artifacts/training_v5_run_20261030.json) 追加wheelの指定入力パスが存在せず、導入前に停止。torchvision修復の実機確認と学習stepは未到達。

- 2026-10-30T21:09:03.393219+09:00 学習v5を2026-10-30T21:07:48.345162+09:00に1回push。version指定状態=RUNNING、依存版/SHA/import確認=False、CPU/CUDA画像演算=False、Gemma4 class import=False、tokenizer照合=False、lossログ=False。 [v5実行証拠](artifacts/training_v5_run_20261030.json)

- 2026-10-30T20:43:01.749787+09:00 学習v4観測。2026-10-30T20:32:18.215422+09:00に1回push。version指定状態=ERROR、SDK版・SHA・import確認=True、Accelerate読み込み=True、tokenizer照合=False、学習lossログ=False。 [v4実行証拠](artifacts/training_v4_run_20261030.json) SDKの固定版・SHA・実importとAccelerate初期化はKaggleでも成功。続くGemma4Config/tokenizer初期化がtorchvision::nmsの演算子欠損で停止。torchvisionは固定bundleに含まれず元環境から読み込まれたが、版とbinary読込原因は未確認。学習stepと学習済みモデル出力はない。

- 2026-10-30T20:34:43.622762+09:00 学習v4観測。2026-10-30T20:32:18.215422+09:00に1回push。version指定状態=RUNNING、SDK版・SHA・import確認=False、Accelerate読み込み=False、tokenizer照合=False、学習lossログ=False。 [v4実行証拠](artifacts/training_v4_run_20261030.json)

- 2026-10-30T19:10:03.779355+09:00 観測記録更新。修正版学習v3は2026-10-30T18:58:29.076153+09:00に1回push済み。現在のversion指定状態はERROR。新しいprocess照合=True、依存修正SHA照合=True、Accelerate読み込み=False、tokenizer照合=False、学習lossログ=False。 [v3実行証拠](artifacts/training_v3_run_20261030.json) 修正ファイルSHAと新process移行は確認済みだが、Accelerateが読み込むboto3とbotocoreの不整合（DocumentModifiedShapeのimport失敗）で停止。botocore 1.41.5の導入をログで確認。boto3の版は未確認。tokenizer確認・学習step・モデル保存には未到達。

- 2026-10-30T19:02:03.966534+09:00 観測記録更新。修正版学習v3は2026-10-30T18:58:29.076153+09:00に1回push済み。現在のversion指定状態はRUNNING。新しいprocess照合=False、依存修正SHA照合=False、Accelerate読み込み=False、tokenizer照合=False、学習lossログ=False。 [v3実行証拠](artifacts/training_v3_run_20261030.json)

- 2026-10-30T17:16:59.962128+09:00 学習v2のAccelerate循環importを局所修正。固定wheelのSHAを照合し、bnb.pyの2関数が使用するimportだけを関数内へ移した。元sourceで失敗を再現し、修正後の読み込みと関数呼び出し、計算本体の不変性、version・SHA・receiptの拒否条件を検査。実験テスト34件、check-exp、validate-exp通過。送信package全3ファイルを照合済み。教師・モデル・学習条件・依存versionは維持。Kaggleでの修正確認と学習は未実施、追加pushなし。 [修復証拠](artifacts/accelerate_import_repair_20261030.json)

- 2026-10-30T16:17:09.388869+09:00 観測記録更新。修正版学習v2は2026-10-30T16:03:03.126353+09:00に1回push済み。現在のversion指定状態はERROR。新しいprocess照合=True、tokenizer照合=False、学習lossログ=False。 [v2実行証拠](artifacts/training_v2_run_20261030.json) Accelerateの循環importでtokenizer読み込み前に停止。新processへの移行は確認済み。今回の依存修復は未検証。

- 2026-10-30T16:05:53.078658+09:00 承認済み修正版学習v2を1回push。現在のversion指定状態はRUNNING。新しいprocess照合=False、tokenizer照合=False、学習lossログ=False。 [v2実行証拠](artifacts/training_v2_run_20261030.json)

- 2026-10-30T15:00:55.005046+09:00 学習v1のERROR終了をversion指定APIとログで確認。NumPy 2.0.2から2.3.5への導入後、AutoTokenizer import中に`numpy._core.umath`の`_center` ImportError。学習step未開始、学習効果は未評価。旧モジュールがメモリに残った可能性が高いがv1ではloaded versionを未記録。依存導入後は新しいPython processへ移し、source/config/wheel manifestと元の期限を照合する修正を実装。設定・入力接続・学習条件は同一。対象21テストとcheck-exp・validate-expを通過、package全同梱ファイル照合済み。Kaggleでの修正確認は未実施、追加pushは承認待ち。 [修復証拠](artifacts/training_process_repair_20261030.json)

- 2026-10-30T14:32:54.908759+09:00 初回学習Notebook v1を1回push。version指定状態RUNNING、最新段階=training_wheels_verify_start。GPU実測=確認済み、lossのログ=未確認。学習2047例・dev101例、1条件・1 epoch、対照再学習なし。追加pushなし、定期監視PAUSED。 [学習実行証拠](artifacts/training_run_20261030.json)

- 2026-10-30T14:14:11.613701+09:00 統合Notebook v1はCOMPLETE。13保存元の全58271ファイルとmanifestをKaggle上で再検証し、5219課題の処理結果から教師2148例（train 2047、dev 101）を統合。課題・編集操作・token列の重複、リポジトリ分割の重複、confirm教師混入は0。元のtoken・label・maskを維持。統合出力と学習wheel Datasetのmanifest SHAを固定してtrain入力へ接続し、送信前パッケージを検証。学習条件は維持。GPU学習・比較は未開始、定期監視PAUSED。 [教師データ統合と学習入力確認](artifacts/training_input_assessment_20261030.json)

- 2026-10-30T13:06:15.842745+09:00 Hydrus教師生成v1はCOMPLETE。3課題すべてで環境・教師テストを通過し、教師9例を保存。検証用v1もCOMPLETEとなり、全125ファイルとmanifest、課題契約・集計・分割をKaggleで検証。既存5216課題・2139例を一度だけ含め、全5219/5219課題の処理結果・教師2148例が保存検証済み。全課題が学習例になった意味ではない。教師データの統合と学習・比較は未実施。定期監視PAUSED。 [Hydrus教師生成と保存検証](artifacts/hydrus_final_assessment_20261030.json)

- 2026-10-30T11:58:03.425374+09:00 保存検証round7 v2がCOMPLETE。新4本の全7420ファイルと4個のmanifest、課題契約・分割・教師集計を検証。新698課題・274例を一度だけ加え、全ファイル検証済み5216/5219課題・教師2139例。残りはHydrus590/591/593の3課題。元出力は保持、定期監視PAUSED。 Hydrus教師生成v1を開始。version指定状態RUNNING。起動ログは未確認。新規task_resultは0件。 [最新の継続記録](artifacts/final_continuation_observation_20261030.json) [保存検証v2の再実行](artifacts/corpus_verify_round7_v2_retry_20261030.json)

- 2026-10-30T11:47:17.491897+09:00 保存検証round7 v2がCOMPLETE。新4本の全7420ファイルと4個のmanifest、課題契約・分割・教師集計を検証。新698課題・274例を一度だけ加え、全ファイル検証済み5216/5219課題・教師2139例。残りはHydrus590/591/593の3課題。元出力は保持、定期監視PAUSED。 [最新の継続記録](artifacts/final_continuation_observation_20261030.json) [保存検証v2の再実行](artifacts/corpus_verify_round7_v2_retry_20261030.json)

- 2026-10-30T11:33:38.236912+09:00 保存検証の修正版v2を1回開始し、送信metadataを照合。v1の失敗とは分けて記録。新4本の全ファイル検証は結果待ち。定期監視PAUSED。 [保存検証v2の再実行](artifacts/corpus_verify_round7_v2_retry_20261030.json)

- 2026-10-30T11:32:19.402489+09:00 ユーザーが修正版v2を1回承認。v1のERRORと元4本v1のCOMPLETEをversion指定で確認。502件のテストを通過したパッケージのSHAを再照合。CPU・internet無効、GPU quota対象外。 [保存検証v2の再実行](artifacts/corpus_verify_round7_v2_retry_20261030.json)

- 2026-10-30T11:29:10.618838+09:00 ユーザーが修正版v2を1回承認。v1のERRORと元4本v1のCOMPLETEをversion指定で確認。502件のテストを通過したパッケージのSHAを再照合。CPU・internet無効、GPU quota対象外。 [保存検証v2の再実行](artifacts/corpus_verify_round7_v2_retry_20261030.json)

- 2026-10-30T07:44:16.816455+09:00 新4本の全ファイル検証corpus_verify_round7 v1は07:21 JSTにERRORを確認。途中保存用の検証条件が全件完了のmanifestを誤って拒否し、merge_generation_identity_mismatchとなった。元出力の破損を検出した結果ではない。完了状態と件数を明示照合する修正と502件のtest-exp、check-exp、strict validate-expが通過。同一Notebookの修正版v2用パッケージと埋め込み設定を検証済み、追加pushは未実施。新698課題・274例の全ファイル再検証は未完了。Hydrus590/591/593の教師生成は承認済みで、保存検証成功後に開始予定。元4本のsource・manifest・versionを保持し、定期監視はPAUSED。 [保存検証v1の失敗と修正](artifacts/corpus_verify_round7_repair_20261030.json)

- 2026-10-30T07:06:38.684126+09:00 新4本のv1は全てCOMPLETEかつexecution_finished=true。001/002/003/004は175/175/174/174課題を全件処理し、教師82/55/69/68例を保存。今回698課題・教師274例、保存済み累計5216/5219課題・教師2139例。処理件数には環境・テスト不成立の結果も含み、全件を学習例として採用した意味ではない。残りはHydrus590/591/593の3課題。manifest、担当ID、設定SHA、集計、先頭末尾checkpointのSHAと契約は一致。新出力の全ファイル再検証は未実施。起動用PID2097は終了済み、execution.lockは空き。追加push・cancelなし、定期監視PAUSED。 [4本の終了と保存出力の照合](artifacts/teacher_round6_observation_20261030.json)

- 2026-10-29 20:23 JST: 新4本のv1はすべてRUNNING。003・004は入力探索・検証ログを確認、001・002はログ未取得。新規課題結果・公開出力はまだ未確認のため、保存済み件数への加算は行っていない。[最新のversion別観測](artifacts/teacher_remaining_run_20261029.json)

- 2026-10-29T20:18:43.534866+09:00 保存検証済み4518課題・教師1865例を保持し、独立した698課題を175/175/174/174件で新4本へ割り当てた。Hydrus590/591/593の3課題は未処理のまま保持。診断v2では3課題とも空パッチの必須失敗と正解パッチの全テスト成功をログで確認したが、Kaggle側で取消・公開出力なし。取消の直接原因は未確定。今回の継続工程: four_workers_started_controller_finished。元workerの出力・source・versionを維持。 [独立した698課題の並列継続](artifacts/teacher_remaining_run_20261029.json)

- 2026-10-29T20:17:57.475220+09:00 保存検証済み4518課題・教師1865例を保持し、独立した698課題を175/175/174/174件で新4本へ割り当てた。Hydrus590/591/593の3課題は未処理のまま保持。診断v2では3課題とも空パッチの必須失敗と正解パッチの全テスト成功をログで確認したが、Kaggle側で取消・公開出力なし。取消の直接原因は未確定。今回の継続工程: preparing_four_workers。元workerの出力・source・versionを維持。 [独立した698課題の並列継続](artifacts/teacher_remaining_run_20261029.json)

- 2026-10-29T20:00:36.140450+09:00 新3本の全8800ファイルとmanifestをKaggle上で検証。累計4518/5219課題・教師1865例、残り701課題。HydrusのW3C語彙ファイルをSHA固定してオフラインで供給する修正を実装。元テストと合格条件を維持し、check-exp・495件のtest-exp・validate-expが通過。明示承認された診断v2を1回開始し、送信metadataを照合。最新状態はRUNNING。最新工程はdiagnostic_resources。004 v1は取消・公開出力なし。最終ログは経過27176秒のHydrus593 empty test_started。取消の直接原因は未確定で、未保存146課題・47例は加算しない。教師workerの再実行・cancelなし、定期監視PAUSED。 [保存検証とHydrus修復](artifacts/verification_and_hydrus_repair_20261029.json)

- 2026-10-29T19:59:30.819718+09:00 新3本の全8800ファイルとmanifestをKaggle上で検証。累計4518/5219課題・教師1865例、残り701課題。HydrusのW3C語彙ファイルをSHA固定してオフラインで供給する修正を実装。元テストと合格条件を維持し、check-exp・495件のtest-exp・validate-expが通過。明示承認された診断v2を1回開始し、送信metadataを照合。最新状態はRUNNING。起動ログ未確認で、課題処理の開始は未確定。004 v1は取消・公開出力なし。最終ログは経過27176秒のHydrus593 empty test_started。取消の直接原因は未確定で、未保存146課題・47例は加算しない。教師workerの再実行・cancelなし、定期監視PAUSED。 [保存検証とHydrus修復](artifacts/verification_and_hydrus_repair_20261029.json)

- 2026-10-29T19:58:41.299540+09:00 新3本の全ファイル検証v1をKaggleで実行中。公開保存分4518/5219課題・教師1865例、残り701課題。全ファイル検証済みの累計への反映は検証結果待ち。HydrusのW3C語彙ファイルをSHA固定してオフラインで供給する修正を実装。元テストと合格条件を維持し、check-exp・495件のtest-exp・validate-expが通過。明示承認された診断v2を1回開始し、送信metadataを照合。最新状態はRUNNING。起動ログ未確認で、課題処理の開始は未確定。004 v1は取消・公開出力なし。最終ログは経過27176秒のHydrus593 empty test_started。取消の直接原因は未確定で、未保存146課題・47例は加算しない。教師workerの再実行・cancelなし、定期監視PAUSED。 [保存検証とHydrus修復](artifacts/verification_and_hydrus_repair_20261029.json)

- 2026-10-29T19:53:31.746723+09:00 新3本の全ファイル検証v1をKaggleで実行中。公開保存分4518/5219課題・教師1865例、残り701課題。全ファイル検証済みの累計への反映は検証結果待ち。HydrusのW3C語彙ファイルをSHA固定してオフラインで供給する修正を実装。元テストと合格条件を維持し、check-exp・495件のtest-exp・validate-expが通過。明示承認された診断v2を1回開始し、送信metadataを照合。最新状態はRUNNING。起動ログ未確認で、課題処理の開始は未確定。004 v1は取消・公開出力なし。最終ログは経過27176秒のHydrus593 empty test_started。取消の直接原因は未確定で、未保存146課題・47例は加算しない。教師workerの再実行・cancelなし、定期監視PAUSED。 [保存検証とHydrus修復](artifacts/verification_and_hydrus_repair_20261029.json)

- 2026-10-29T19:30:02.116417+09:00 新4本のv1をversion指定API・ログ・公開出力で照合。001/002/003は期限前の途中保存で216/228/347課題、教師73/97/146例。新791課題・316例を加え公開保存分4518/5219課題・教師1865例、残り701課題。manifest・担当ID・config・集計・先頭末尾checkpointのSHAは一致、新出力の全ファイル再検証は未実施。004はCanceled by backend.、Hydrus593のempty test_startedでログ終了。146課題・47例は出力未保存のため除外。Hydrus590/591診断は完走し取消を再現せず、両課題で正解適用前後ともW3C Hydra語彙URLの名前解決失敗を確認。取消の直接原因は未確定。起動・観測用プロセスは終了、8ロックは空き。追加push・cancelなし、定期監視PAUSED。 [今回の状態と保存出力](artifacts/teacher_round5_observation_20261029.json)

- 2026-10-26T23:42:45.245125+09:00 検証済み3727課題・教師1549例を保持し、未処理1490課題を373/373/372/372件で別名の4本へ割り当てた。Hydrus590/591の2課題は診断待ちとして未処理のまま保持。元workerの出力・versionを維持。工程: four_workers_started_controller_finished。 [残り課題の再開記録](artifacts/teacher_remaining_run_20261026.json)

- 2026-10-26T23:38:40.960726+09:00 検証済み3727課題・教師1549例を保持し、未処理1490課題を373/373/372/372件で別名の4本へ割り当てた。Hydrus590/591の2課題は診断待ちとして未処理のまま保持。元workerの出力・versionを維持。工程: preparing_four_workers。 [残り課題の再開記録](artifacts/teacher_remaining_run_20261026.json)

- 2026-10-26T21:33:58.895455+09:00 新出力4本の全7062ファイルと各manifest、課題契約・集計をKaggleで検証済み。既存分を一度だけ含め3727/5219課題・教師1549例、残り1492課題。005 v9の未保存185課題・51例は除外。Hydrus診断v1はRUNNING。起動ログ未確認で、再現実行の開始は未確定。教師workerは再実行していない。定期監視PAUSED。 [全ファイル検証と005の診断](artifacts/output_verification_and_hydrus_20261026.json)

- 2026-10-26T21:26:48.213455+09:00 新出力4本の全7062ファイルと各manifest、課題契約・集計をKaggleで検証済み。既存分を一度だけ含め3727/5219課題・教師1549例、残り1492課題。005 v9の未保存185課題・51例は除外。Hydrus診断v1はRUNNING。起動ログ未確認で、再現実行の開始は未確定。教師workerは再実行していない。定期監視PAUSED。 [全ファイル検証と005の診断](artifacts/output_verification_and_hydrus_20261026.json)

- 2026-10-26T20:32:19.275012+09:00 2026-10-26T20:30:10.879902+09:00の照合で全5本が終了。001 v6・002 v5・003 v7・004 v6はCOMPLETEだが時間制限前の途中保存で、新規課題は0/223/200/197件、教師例は0/86/56/106例。001は旧方式の入力検証に時間を使い、課題処理に入る前に途中保存。005 v9はCANCEL_ACKNOWLEDGED、理由Canceled by backend.。185課題・教師51例はログのみ、公開出力0件のため加算しない。v8と同じHydrus課題590で、今回はgold test_startedでログ終了。直接原因は未確定。既存3107課題・教師1301例を一度だけ含め、公開保存分は3727/5219課題・教師1549例、残り1492課題。manifest・担当ID・集計・代表checkpointのSHAを照合したが、新出力の全ファイル再検証は未実施。起動用プロセスは正常終了済み、3ロックは空き。001のファイル・設定・stateを維持。追加push・cancelなし、定期監視PAUSED。[今回の状態と保存出力](artifacts/teacher_round4_assessment_20261026.json) [001を維持した4本の再開](artifacts/corpus_four_run_20261025.json)

- 2026-10-25T19:02:55.713380+09:00 005 v9を1回開始し、version指定APIでRUNNINGを確認。起動ログ10807 bytes、新規課題結果0件。送信metadataを照合。001〜004のstate・ファイルを維持し、起動プロセス終了と3ロック解放を確認。v8の185課題・教師51例は未保存として集計から除外。定期監視PAUSED。[005 v9の起動照合](artifacts/worker005_v9_observation_20261025.json) [001を維持した4本の再開](artifacts/corpus_four_run_20261025.json)

- 2026-10-25T19:01:41.939395+09:00 005だけ同一条件v9を1回開始。担当386課題を再処理し、v8の未保存185課題・教師51例を加算しない。他4本のstate・ファイル・設定を維持。定期監視PAUSED。[005 v9再実行](artifacts/worker005_v9_retry_20261025.json) [001を維持した4本の再開](artifacts/corpus_four_run_20261025.json)

- 2026-10-25T19:01:34.835429+09:00 ユーザーが005の再実行を明示承認。v8の取消・公開出力なし、保存済み入力のverification SHA、送信パッケージと設定の同一性を確認。CPU・internet無効でv9を1回実行予定。GPU quota確認はCPUのため対象外。185課題・教師51例は未保存。[005 v9再実行](artifacts/worker005_v9_retry_20261025.json) [001を維持した4本の再開](artifacts/corpus_four_run_20261025.json)

- 2026-10-25T18:59:51.648149+09:00 ユーザーが005の再実行を明示承認。v8の取消・公開出力なし、保存済み入力のverification SHA、送信パッケージと設定の同一性を確認。CPU・internet無効でv9を1回実行予定。GPU quota確認はCPUのため対象外。185課題・教師51例は未保存。[005 v9再実行](artifacts/worker005_v9_retry_20261025.json) [001を維持した4本の再開](artifacts/corpus_four_run_20261025.json)

- 2026-10-25T18:53:00.964541+09:00 18:46 JSTのversion指定APIで005 v8のCANCEL_ACKNOWLEDGED、理由Canceled by backend.を確認。185課題・教師51例はログのみで公開出力0件のため累計へ加算しない。検証済み保存分3107課題・教師1301例を維持。最後はhttp-apis__hydrus-590のtask_install。以前の001 v4/v5は同じリポジトリの課題591のgoldテストで取消となったが、今回の直接原因・取消主体・時間上限やメモリ不足との関係は未確定。001 v6・002 v5・003 v7・004 v6はRUNNING。新規課題結果は順に0・110・83・79件、教師例は0・63・8・43例で、保存済み件数とは区別する。001は入力検証の増加を確認。起動用PID24681は正常終了済み、2ロックは空き。001のファイル・設定・stateを維持。今回の追加push・cancelなし、定期監視PAUSED。[取消と他workerの照合](artifacts/corpus_four_cancel_assessment_20261025.json) [001を維持した4本の再開](artifacts/corpus_four_run_20261025.json)

- 2026-10-25T13:53:31.449339+09:00 保存用round4 v1の公開出力で全34864ファイル、保存済み3107課題・教師1301例、manifestと分割のSHAを照合。001 v6の567課題を予約し、重複・欠落なく残る1545課題を387/386/386/386件に分割。切替後のcheck-exp・469件のtest-exp・strict validate-exp通過後、13:49〜13:50 JSTに002 v5・003 v7・004 v6・005 v8を各1回開始。13:51 JSTのversion指定APIと全5本の起動・入力検証ログを確認。新規課題結果は各0件で、入力検証の短縮効果は未測定。001の送信済みファイル・設定・stateを維持。起動用PID24681は正常終了、2本のOSロックは解放済み。定期監視PAUSED。[公開された全ファイル検証結果](artifacts/corpus_four_verified_20261025/artifacts/corpus_saved/verification.json) [起動後の照合](artifacts/corpus_four_observation_four_started_20261025.json) [001を維持した4本の再開](artifacts/corpus_four_run_20261025.json)

- 2026-10-25T13:50:41.340973+09:00 全ファイル検証後、入力検証修正版の002〜005を4本並列で再開。001 v6の担当・実行・送信済みファイル・設定・stateを維持。単発の起動処理は終了し、定期監視PAUSED。 [001を維持した4本の再開](artifacts/corpus_four_run_20261025.json)

- 2026-10-25T13:47:50.372248+09:00 保存出力の全ファイル検証と課題契約・集計・manifest SHA照合が完了。保存済み3107課題を一度だけ継承し、001の567課題を除いた1545課題を4本へ割り当てた。 [001を維持した4本の再開](artifacts/corpus_four_run_20261025.json)

- 2026-10-25T12:35:31.043036+09:00 001 v6を維持し、既存統合出力と他4本の保存出力を全ファイル検証するCPU Notebookを1回開始。internet無効、GPU不要。定期監視PAUSED。 [001を維持した4本の再開](artifacts/corpus_four_run_20261025.json)

- 2026-10-25T12:20:45.098163+09:00 入力検証の修正を完了。128個の保存出力を課題開始前に一括検証・配置していたため、002 v4は約284GBの検証に少なくとも9時間32分を使用し、新規課題0件で途中保存となった。固定manifestを索引化し、使用する課題のreceipt・wheel・snapshot・Python全ファイルを使用前に検証する方式へ修正。読み取り専用の同じPythonはSHAと検証済みファイルの配置を再利用し、使用しない過去出力は読み込まない。入力の選択順、教師生成・採点・保存関数、破損拒否、Sphinx索引、絶対期限を維持。464件のtest-exp、check-exp、validate-expが通過し、別ディレクトリに修正候補5本を生成。Kaggleへの反映と短縮時間の実測は未実施。001 v6は12:19 JSTのversion指定APIでRUNNING、検証件数は65,150ファイル・86,599,927,423 bytesへ増加、課題結果は0件。全workerの送信済みファイル・設定・stateのSHA一致を確認。追加push・cancelなし、定期監視PAUSED。 [入力検証の修正と検査結果](artifacts/task_input_validation_repair_20261025.json)

- 2026-10-25T12:04:11.702726+09:00の照合で002 v4・003 v6・004 v5・005 v7はCOMPLETE、全4本とも時間制限前の途中保存。処理済み課題は順に0・374・190・156件、教師例は0・142・63・74例。新規720課題・279例を一度だけ加えて累計3107/5219課題・教師1301例、未保存分2112課題。manifest・担当課題ID・ログ・代表checkpointのSHAを照合したが、今回の新出力の全ファイル再検証は未実施。002は入力検証だけで少なくとも34309.847秒（約9時間32分）を使い、新規課題処理前に途中保存。001 v6はRUNNINGで、入力検証59350ファイル・78744746450 bytesまで増加、新規課題0件。001の実行・stateを維持。ローカル起動用PID15768は正常終了済み、3ロックは空き。追加push・cancelなし、定期監視PAUSED。 [4本の保存出力と001の照合](artifacts/teacher_round3_assessment_20261025.json)

- 2026-10-25T09:21:45.907343+09:00 001だけ同一条件v6を1回再実行し、version指定APIでRUNNINGを確認。起動ログ10281 bytes、新規task_resultは0件。元v5の14課題・教師2例は未保存のため加算せず、担当567課題を再処理する。他4本のstate・送信ファイルを維持し、ローカル起動処理の終了と3つのOSロック解放を確認。定期監視はPAUSED。 [001 v6の実行記録](artifacts/worker001_v6_retry_20261025.json)

- 2026-10-25T09:20:00.557396+09:00 ユーザーの再実行指示に従い001だけ同一条件v6を1回開始。検証済み入力を維持し、担当567課題を最初から実行する。v5の未保存14課題・教師2例を加算しない。CPU・internet無効、他4本のstate・ファイルを維持。原因修復ではなく同条件再実行で、定期監視PAUSED。 [001 v6の実行記録](artifacts/worker001_v6_retry_20261025.json)

- 2026-10-25 09:08 JST: 001 v5の取消・公開出力なしを確認。v4と同じHydrus課題の正解パッチ適用後テスト開始でログが途切れ、直接原因は未確定。他4本は実行中。追加pushなし、定期監視PAUSED。[001 v5の取消照合](artifacts/worker001_v5_cancellation_assessment_20261025.json) 同じ課題・段階での再発は確認できたが、直接原因を特定したものではない。未保存の14課題・教師2例を成果に加算しない。学習効果は未検証。

- 2026-10-25 01:20 JST: 4本の新保存出力と既存統合出力をKaggle上で全ファイル検証し、公開された検証結果と課題一覧を照合して、001を含む残り課題を5本で再開した。[全ファイル検証結果](artifacts/corpus_continuation_verified_20261025/artifacts/corpus_saved/verification.json)と[起動後の照合](artifacts/corpus_continuation_observation_20261025.json)を参照する。4本では入力探索が進んでいる。003 v6はRUNNING表示だが起動ログ未取得で、停止確定ではない。全5本の新規課題結果はまだ未確認であり、既存保存件数を新規進捗とは扱わない。学習・比較結果と実験採否は未確定。

- 2026-10-25T01:17:28.788664+09:00 保存出力の全ファイル検証を終え、未処理課題の教師生成を5本で再開。起動用の単発処理は正常終了。定期監視はPAUSED [並列再開の実行証拠](artifacts/corpus_parallel_run_20261023.json)。

- 2026-10-25T01:15:24.824255+09:00 Kaggle上で保存出力の全ファイル・課題契約・教師集計を検証し、未処理課題の重複・欠落のない5分割を確認。保存済み件数は一度だけ引き継ぐ [並列再開の実行証拠](artifacts/corpus_parallel_run_20261023.json)。

- 2026-10-25T00:59:21.014085+09:00 新しい保存用NotebookをCPU・internet無効・固定Dockerで1回開始。既存統合出力と4本の新出力を全件検証後、001を含む未処理課題を5本で再開する。定期監視はPAUSED [並列再開の実行証拠](artifacts/corpus_parallel_run_20261023.json)。

- 2026-10-25T00:52:04.708102+09:00 2026-10-25 00:50 JST照合: 001 v4はKaggle側の取消確定で公開出力なし。14課題・教師2例のログは未保存として集計から除外。取消の詳細原因は未確定。002 v3・003 v5・004 v4・005 v6は正常終了し時間制限前に途中保存。新規776課題・教師271例、既存分を一度だけ含め累計2387/5219課題・教師1022例、残り2832課題。manifest・課題ID・ログ・選択checkpointのSHAを照合済み。新出力の全ファイル再検証は未実施。ローカル起動処理は正常終了済み・ロック解放済み。定期監視PAUSED、追加push・cancelなし。[今回の照合結果](artifacts/teacher_workers_end_assessment_20261025.json) [並列再開の実行証拠](artifacts/corpus_parallel_run_20261023.json)。

- 2026-10-24 11:31 JST: 保存出力全ファイルのKaggle上での再検証と、残り課題の5本並列再開が成立した。[全ファイル検証結果](artifacts/corpus_continuation_verified_20261024/artifacts/corpus_saved/verification.json)と[起動後の照合](artifacts/corpus_continuation_observation_20261024.json)を参照する。全5本の起動・入力検証ログを確認し、新規課題結果はまだ未確認。旧versionの件数を新規生成の進捗とは扱わない。学習・比較結果と実験採否は未確定。

- 2026-10-24T11:30:12.097947+09:00 保存出力の全ファイル検証を終え、未処理課題の教師生成を5本で再開。起動用の単発処理は正常終了。定期監視はPAUSED [並列再開の実行証拠](artifacts/corpus_parallel_run_20261023.json)。

- 2026-10-24T11:15:32.714697+09:00 Kaggle上で保存出力の全ファイル・課題契約・教師集計を検証し、未処理課題の重複・欠落のない5分割を確認。保存済み件数は一度だけ引き継ぐ [並列再開の実行証拠](artifacts/corpus_parallel_run_20261023.json)。

- 2026-10-24T10:42:51.845711+09:00 新しい保存用NotebookをCPU・internet無効・固定Dockerで1回開始。6つの保存出力を全件検証後、未処理課題を5本で再開する。定期監視はPAUSED [並列再開の実行証拠](artifacts/corpus_parallel_run_20261023.json)。

- 2026-10-24T10:16:50.947387+09:00 5本とも正常終了し時間制限前の途中保存。保存manifest・ログ・担当集合を照合。新規703課題・教師304例、既存分を一度加えて1611/5219課題・教師751例。新出力の全ファイル再検証は未実施。定期監視PAUSED [並列再開の実行証拠](artifacts/corpus_parallel_run_20261023.json)。

- 2026-10-23T21:32:31.040302+09:00 明示承認に従い001だけ同一条件のv3を1回開始。担当863課題を最初から実行し、v2の94件は引き継ぎに加算しない。他4本を維持。定期監視PAUSED [並列再開の実行証拠](artifacts/corpus_parallel_run_20261023.json)。

- 2026-10-23T21:29:42.629336+09:00 001 v2の取消確定、94課題の結果ログ、公開出力なしを確認。途中成果の引き継ぎは未成立。同一条件の001 v3を準備済み・追加実行判断待ち。他4本はRUNNING表示、定期監視PAUSED [並列再開の実行証拠](artifacts/corpus_parallel_run_20261023.json)。

- 2026-10-23T21:28:30.411231+09:00 001 v2はユーザー申告に対応して取消確定を確認。他4本の実行を維持。定期監視PAUSED [並列再開の実行証拠](artifacts/corpus_parallel_run_20261023.json)。

- 2026-10-23T16:49:47.732936+09:00 003修正版v4を1回開始し、Kaggleでtokenizer全8ファイルのSHA一致と公式wheel41ファイルの検証完了を確認。他4本を維持。新規課題結果はまだ未確認。定期監視PAUSED [並列再開の実行証拠](artifacts/corpus_parallel_run_20261023.json)。

- 2026-10-23T16:46:58.979344+09:00 明示承認に従い003だけ修正版v4を1回開始。固定tokenizer Datasetへ切り替え、他4本の実行・ファイル・stateを維持。定期監視PAUSED [並列再開の実行証拠](artifacts/corpus_parallel_run_20261023.json)。

- 2026-10-23T16:38:29.431149+09:00 003 v3のモデル入力接続失敗を、005と同じ固定tokenizer Dataset接続へ修正。全8ファイル照合・課題条件の不変・対象検査を確認。003 v4は追加実行の判断待ち。他4本の実行・送信パッケージを維持。定期監視PAUSED [並列再開の実行証拠](artifacts/corpus_parallel_run_20261023.json)。

- 2026-10-23T16:30:06.836594+09:00 入力検証修正版5本を各1回送信。001 v2・002 v2・004 v3・005 v5は起動ログあり。001・002では入力探索の進捗ログを確認。003 v3はコード開始前のモデル入力接続でERROR。新しい課題結果は未確認。追加retryなし、定期監視PAUSED [並列再開の実行証拠](artifacts/corpus_parallel_run_20261023.json)。

- 2026-10-23T16:26:49.830035+09:00 ユーザー停止後の入力検証修正版を各1回開始: 001 v2、002 v2、003 v3、004 v3、005 v5。既存入力・課題分割を維持。新しい進捗ログを確認する。定期監視PAUSED [並列再開の実行証拠](artifacts/corpus_parallel_run_20261023.json)。

- 2026-10-23T16:24:14.481791+09:00 起動記録更新による送信パッケージの不一致をローカル検査が検出し、5本ともKaggle送信前に停止。準備順序の修正後、Notebook本体・入力metadataの不変と元versionを再確認して続行した。[送信前検査の記録](artifacts/input_verification_retries_local_validation_20261023.json)。

- 2026-10-23T16:14:04.398558+09:00 承認済みの再実行処理が終了し、一部対象は原因未確認または操作結果未確定のため保留。 [並列再開の実行証拠](artifacts/corpus_parallel_run_20261023.json)。

- 2026-10-23T16:11:56.072252+09:00 入力探索の共有・読み取り専用入力のSHA再利用・進捗ログを5本の候補へ実装し、420件のテストとcheck-expを通過。候補はKaggle未反映。応答待ちのローカル処理はPID17449で復帰し、120秒の照会上限・両OSロック・新しい応答を確認。既存5本のversionと再実行承認を維持。定期監視PAUSED [並列再開の実行証拠](artifacts/corpus_parallel_run_20261023.json)。

- 2026-10-23T15:42:08.009509+09:00 5本ともパッケージ導入後の課題結果は未確認。001・002・004は設定照合の既知不具合を含む旧実行で、003 v2・005 v4は修正版。ローカル継続処理も状態更新が止まり応答待ちの疑い。停止確定ではなく進捗未確認として保持。定期監視PAUSED [並列再開の実行証拠](artifacts/corpus_parallel_run_20261023.json)。

- 2026-10-23T13:07:46.501325+09:00 003はv1の設定照合失敗後、既存承認に基づくv2が12:37 JSTに開始済み。v2の依存パッケージ導入完了を確認し、新規課題件数は未確認。005 v4は入力検証済み。他の実行・承認済み継続を維持。定期監視PAUSED [並列再開の実行証拠](artifacts/corpus_parallel_run_20261023.json)。

- 2026-10-23T12:59:18.299123+09:00 005 v4のKaggle起動と固定版tokenizer全8ファイルのSHA検証を確認し、依存パッケージ準備へ進行。課題処理件数はまだ未確認。他4本の実行・承認済み継続は維持。定期監視PAUSED [並列再開の実行証拠](artifacts/corpus_parallel_run_20261023.json)。

- 2026-10-23T12:55:03.757048+09:00 明示承認に従い005だけ修正版v4を1回開始。固定版tokenizerの小さい入力へ切り替え、他4本の実行・承認済み継続を維持。定期監視PAUSED [並列再開の実行証拠](artifacts/corpus_parallel_run_20261023.json)。

- [005のモデル入力修復](artifacts/worker005_tokenizer_repair_20261023.json): 005の反復失敗はコード開始前のKaggle model mount。個別ファイルAPIでは同じ固定版を取得できたため、教師生成に不要なモデル重みの接続を外した。Kaggle内部で接続が失敗した詳細原因は未確定であり、ファイル容量が原因と断定しない。その後、明示承認された[修正版v4](artifacts/worker005_v4_retry_20261023.json)の起動と固定tokenizer全8ファイルのSHA検証を確認した。入力接続は復旧し、依存パッケージの準備へ進んだ。課題処理件数と教師生成の成立はまだ未確認。

- 2026-10-23T12:52:40.308056+09:00 005 v3のモデル入力接続失敗に対し、同じ固定版tokenizerだけを検証済み非公開Datasetへ分離する修正を完了。修正版v4は追加push承認待ち。他4本の実行と承認済み継続処理は維持。定期監視PAUSED [並列再開の実行証拠](artifacts/corpus_parallel_run_20261023.json)。

- 2026-10-23T12:37:35.150736+09:00 設定照合修正版を開始: 003 v2、005 v3。残る対象は旧versionの終了と同じ失敗原因の確認後だけ各1回再実行。実行中のcancelなし。定期監視PAUSED [並列再開の実行証拠](artifacts/corpus_parallel_run_20261023.json)。

- 2026-10-23T12:30:06.586771+09:00 承認済み005 v3を1回送信したが、同じKaggleモデル入力接続エラーでコード開始前に失敗。追加pushは保留。他4本の継続処理はPID7269・OSロック保持で復帰。定期監視PAUSED [並列再開の実行証拠](artifacts/corpus_parallel_run_20261023.json)。

- 2026-10-23T12:28:00.480937+09:00 005 v2のモデル入力接続失敗を受け、明示承認に従い同一条件v3を1回開始。他4本の終了・原因確認後の各1回再実行は実行記録を引き継いで継続。定期監視PAUSED [並列再開の実行証拠](artifacts/corpus_parallel_run_20261023.json)。

- 2026-10-23T12:21:29.376067+09:00 005 v2はKaggle側のモデル入力接続でコード開始前に失敗。前回の設定照合修正は未実行。同一条件v3のパッケージ検証済み・追加push承認待ち。他4本はRUNNING表示で、承認済みの終了・原因確認後の各1回再実行を継続。定期監視PAUSED [並列再開の実行証拠](artifacts/corpus_parallel_run_20261023.json)。

- 2026-10-23T12:11:01.918298+09:00 設定照合修正版を開始: 005 v2。残る対象は旧versionの終了と同じ失敗原因の確認後だけ各1回再実行。実行中のcancelなし。定期監視PAUSED [並列再開の実行証拠](artifacts/corpus_parallel_run_20261023.json)。

- 2026-10-23T12:04:46.163348+09:00 005 v1は初期化後の設定照合不具合で課題処理前に失敗。5本共通の修正と329件のテスト・check-exp・validate-expが完了。保存済み成果と他4本の実行を保持し、追加retryは未承認。[005の失敗と修正](artifacts/teacher_partition_config_repair_20261023.json)。

- 2026-10-23T11:53:30.772786+09:00 5本のパッケージ導入完了と005の修復入力検証ログを確認。課題処理件数は未確認。各workerは分割選択前に全依存入力を検証し、この部分の途中ログが不足している。停止は未確定、追加push・cancelなし。[初期化ログの照合](artifacts/teacher_initialization_assessment_20261023.json)。

- 2026-10-23T09:41:07.775684+09:00 004はKaggle側のモデル入力接続失敗を受け、明示承認に従い同一条件のv2を1回開始。保存済み成果と他4本のstateを維持。定期監視PAUSED [並列再開の実行証拠](artifacts/corpus_parallel_run_20261023.json)。

- 2026-10-23T09:38:01.773130+09:00 保存出力の全ファイル検証と5本の初回開始は成立。004 v1はKaggle側のモデル入力マウントでコード開始前に失敗し、同じ条件のv2を準備済み・追加push承認待ち。他4本はRUNNING表示で新規件数は未確認。単発起動処理は正常終了、定期監視PAUSED [並列再開の実行証拠](artifacts/corpus_parallel_run_20261023.json)。

- 2026-10-23T09:29:37.618921+09:00 data v5の全保存ファイル・課題契約・教師集計を再検証し、未処理課題を重複なく分割した5本を各v1で開始。起動用の単発処理は終了、定期監視はPAUSED [並列再開の実行証拠](artifacts/corpus_parallel_run_20261023.json)。

- 2026-10-23T09:08:46.888532+09:00 保存済みdata v5の全ファイルと課題契約をKaggleで再検証中。検証成功後に未処理課題だけを5本で並行再開する。定期監視はPAUSED [並列再開の実行証拠](artifacts/corpus_parallel_run_20261023.json)。

- 2026-10-23T09:07:47.344653+09:00 並列再開の単発処理が保留。既に開始したNotebookと元出力を保持し、追加pushはしていない。定期監視はPAUSED [並列再開の実行証拠](artifacts/corpus_parallel_run_20261023.json)。

- 2026-10-23T08:44:22.088729+09:00 data v5は期限前に途中保存し正常終了した。Sphinxの入力修復と既存教師の復元が成立し、教師例が増えた。全課題の教師生成・学習・モデル比較は未完了であり、修復成立を学習効果の確認とは扱わない。[data v5の完了照合](artifacts/data_v5_end_assessment_20261023.json)。

- 2026-10-22T10:58:58.598025+09:00 保存用v2の全ファイル検証とdata v5開始を再照合した。保存済み教師とv5の新規生成は区別し、新規課題進捗は未確認。[保存検証とv5開始確認](artifacts/corpus_v2_complete_data_v5_started_20261022.json)。

- 2026-10-22T10:50:46.782683+09:00 保存用v2の全ファイル・manifest検証が成立し、574課題・267教師例を保持してdata v5を1回開始。Sphinxの旧失敗は履歴へ分けて再処理する。単発の継続処理は終了、定期監視PAUSED [継続処理](artifacts/corpus_to_data_v5_continuation.json)・[保存検証](artifacts/corpus_recovery_run_20261022.json)。

- 2026-10-22T10:19:58.047731+09:00 保存用v2で途中成果を取得・検証中。指定private Datasetの全内容SHAと298件のテストを確認済み。全ファイル検証成功後にdata v5を1回開始する継続処理を起動。定期監視はPAUSED [継続処理](artifacts/corpus_to_data_v5_continuation.json)・[保存検証](artifacts/corpus_recovery_run_20261022.json)。

- 2026-10-22にdata v4の最大実行時間超過を確認。ログ上575課題を処理し、59課題から267教師例を生成したが、全体manifest作成前に停止した。入力準備を期限計測に含めない不備とSphinxの入力リンク不備が残る。[タイムアウト調査](artifacts/data_v4_timeout_record_20261022.json)と[課題別件数](artifacts/data_v4_timeout_assessment_20261022.json)を参照。部分成果の完全性・全件教師生成・学習効果は未確認。

- 2026-10-21、修復済み依存入力とSphinxのテスト名対応を接続し、ユーザーの継続指示によりdata v4で教師生成を再開した。起動は1回のみで、単発起動処理は正常終了。全課題での教師生成成立は未確認であり、Gemmaの学習や能力比較の結果ではない。[開始後の照合](artifacts/data_v4_repair_resume_observation_20261021.json)と[入力接続の証拠](artifacts/teacher_repair_connection_20261020.json)を参照する。

- 2026-10-20、ユーザー承認でSphinxの途中で切れた指定名を修正した。10個の短い名前を13個の完全な名前へ固定対応させ、すべての成功を要求する。元課題・テスト・Kaggle出力を保持し、SHA照合済みのv1結果を新しい照合コードでローカル再判定したところ、修正前の必要な1失敗・82成功、正解適用後の必須83成功が成立した。全コマンドの結果も正解適用後154成功・終了コード0。追加Kaggle実行ではない。[再判定の証拠](artifacts/sphinx_test_node_reassessment_20261020.json)を参照する。

- 2026-10-20 22:54 JST、互換性修正版の準備・検証v1の完了を確認。Qiskitは環境検証を通過し、Sphinxも正解適用後の全154テストが成功した。Sphinxの残件は元データの途中で切れた指定テスト名10件の照合であり、依存導入・テスト実行の失敗とは区別する。指定テスト欠損の扱いは緩めず、元の環境判定を未通過として保持。[修正版v1の結果](artifacts/env_compat_verify_v1_assessment_20261020.json)を参照する。

- 2026-10-20、互換性修正をローカル検査まで完了。Databricksの外部サービス条件は現契約での除外理由とし、成功済みMeltanoは保持する。Sphinxでは固定ソースからcacheprovider無効化とfixtureの要求の矛盾を確認し、ユーザー承認後にキャッシュ有効化と公式文書索引の保存を実装した。Kaggleでの改善成立は未検証。[修正証拠](artifacts/compatibility_repair_20261020.json)。

- 2026-10-20 21:30 JST、`env_verify v2`のCOMPLETE、公開manifest・summaryのSHAを確認した。4課題すべてで修正前・正解適用後の依存導入は成功し、空・正解パッチの環境検証はMeltanoの1課題が通過した。Databricksは外部接続を要するテストの設定不足、Sphinx型ヒント拡張はpytestのhook互換性、QiskitはNumPyのAPI互換性で現行条件を満たさなかった。[検証結果と原因](artifacts/env_verify_v2_assessment_20261020.json)を参照する。継続処理は結果保存後に終了した。

- 2026-10-20 21:10 JST、ユーザー承認により修正版`env_verify v2`を1回再実行した。準備済み4課題を再利用し、remote metadataとv2のRUNNINGを確認。空・正解パッチの成立はまだ未確認。[再実行証拠](artifacts/env_verify_v2_retry_20261020.json)を参照する。

- 2026-10-20 20:59 JST、`env_verify v1`の入力接続不備を修復した。保存済み公式wheelの検証後に旧Datasetのパス指定が優先され、pip installと実課題のテスト前に停止していた。修正前の再現と修正後207件のローカルテスト、静的検査・実行パッケージ検証を通過。Kaggle上の修正版は未実行で、検証用v2の追加実行は承認待ち。[失敗と修復の証拠](artifacts/env_verify_v1_failure_repair_20261020.json)を参照する。

- 2026-10-20、修復対象4課題を選び、依存補充とinternet無効での検証を別々のKaggle CPU Notebookとして用意した。準備用v1は4課題すべての準備と全5,590ファイルの保存検証を完了した。保存済み出力を再利用できるが、後段の起動不備により空・正解パッチのテスト結果は未確認。[実行証拠](artifacts/environment_repair_run_20261020.json)を正とする。課題数を絞った実装修復の確認であり、教師生成全体や学習効果の検証ではない。

- 2026-10-20、停止後に依存保存・失敗理由の引き継ぎ・独立した検証環境・再開・時間切れ処理を修復した。[修復証拠](artifacts/environment_repair_20261020.json)にローカル検査と生成NotebookのSHAを記録。この時点では既存wheelの補充と実課題のKaggle検証は未実施だった。

- 2026-10-20 19:13 JSTにdata v3のユーザー停止を確認。代表課題の診断からビルド用依存の保存漏れ、テスト収集エラーでの除外、コンパイル済みモジュール欠損を確認。[停止後の調査結果](../../docs/surveys/exp005-data-v3-failures_20261020.md)を現時点の結論とする。以下のRUNNING・未取得の記述は各観測時点の履歴。Gemmaの学習・比較は未実施。

- 2026-10-20 18:25 JSTのdata v3は132課題中18件が環境検証通過。保存済み準備失敗が現在の処理へ理由付きで引き継がれていないことを確認し、全件続行より失敗調査を優先するよう推奨した。停止は未確認。準備成功後の失敗も混在し、現在の詳細stderrが必要。[失敗調査](artifacts/data_v3_failure_assessment_20261020.json)を参照する。

- 2026-10-20 17:51 JST時点のdata v3ログでは課題検証が進み、最初55件のうち環境検証通過8件、失敗47件を確認した。verified表示には教師生成失敗が隠れ得るため、教師件数は未確定。環境復元の成立率の問題であり、未実施の追加学習効果は評価できない。[課題別結果の確認](artifacts/data_v3_task_result_review_20261020.json)を参照する。

- 2026-10-20 16:25 JSTの調査では、data v3の固定wheelの検証とインストール完了まで確認した。その時点では後続の途中ログと公開出力がなく、教師生成の進捗は未確認だった。RUNNING表示から正常進行や停止は確定しなかった。[当時のログ調査](artifacts/data_v3_quiet_log_diagnosis_20261020.json)を参照する。

- data v2も教師生成前の公式wheel確認で失敗した。保存済み41ファイルのmanifestを基準に入力を特定するよう修正し、親のインストール・評価処理と固定SHAを維持した。ユーザー承認により修正版data v3を一度再実行した。固定wheelの全ファイル検証ログを確認し、教師生成件数はまだ未確認。最新状態は[再実行証拠](artifacts/data_v3_retry_20261020.json)を参照する。[失敗と修復の証拠](artifacts/data_v2_failure_repair_20261020.json)を参照する。

- 2026-10-20に学習用Datasetの登録経路を修復し、private/readyとmanifestの一致を確認した。登録成功の実行証拠はmetricsの`evidence.execution.dataset_registration_repair_20261020`、実行履歴は[SESSION_NOTES.md](SESSION_NOTES.md)。教師生成・学習・比較の成立を意味するものではない。

- 比較対象は親exp001と同じ未追加学習モデル。対照の予測も同じ環境で新たに生成する契約。
- 実装検証は[metrics.json](metrics.json)の`evidence.implementation_validation`、実行コマンドは[SESSION_NOTES.md](SESSION_NOTES.md)を参照。
- 2026-10-14 22:21 JSTに確認したbuild v3のリンク失敗を修正し、2026-10-15にCPU build v4の正常終了を確認した。固定したCUDA runtimeでのリンク・ロード・実行は、ローカルとKaggleの両方で確認した。wheel生成物の回収と全ファイルSHAの照合を終え、停止していた入力取得・継続処理を再開した。最新の進捗は[実行記録](SESSION_NOTES.md)を参照する。
- 2026-10-15に依存準備をKaggle CPUへ移行した。確認済み追加メタデータを小さいprivate Notebookの出力へ保存し、本体で元課題一覧のSHA一致と準備開始を確認した。ローカルの依存準備は停止済み。実機情報・kernel version・ログ参照はmetricsの`evidence.execution.dependency_preparation`を正とする。
- 2026-10-16の確認でdependencies v3のディスク容量不足と、継続処理によるログ切断後の終了誤判定が判明した。公開APIから取得可能な出力はなく、ログ上の処理分を回収済み・再利用可能とは扱わない。出力サイズと空き容量による区切り、課題ごとのキャッシュ破棄、ログ再接続とmanifest公開確認を追加してKaggleで再実行する。実行証拠はmetricsと[実行記録](SESSION_NOTES.md)を参照する。
- 2026-10-16にdependencies v4の正常終了を確認した。設定した出力容量上限で区切られ、保存されたmanifestは依存準備全体の未終了を示す。Kaggle上で出力を検証・保持して次回へ引き継ぐ。数値とSHAはmetricsの`execution.jobs.dependencies.4`を参照する。
- 2026-10-17に保存用Notebookの正常終了と全ファイル検証結果を確認した。終了済みKaggle実行へのログ接続が残っていた監視処理を修正し、確認済み出力を接続してdependencies v5を開始した。準備済み件数と実行証拠はmetricsを参照する。
- 2026-10-17 18:15 JSTに、RUNNINGのまま実進捗を確認できなかった2本をユーザー承認・手動停止後に再実行した。監視と保存処理のログ出力を修正したが、元セッションの無出力の原因は未特定。再開の証拠と限界はmetricsの`execution.progress_diagnosis_20261017`と[実行記録](SESSION_NOTES.md)を参照する。
- 2026-10-20に全31本の入力統合・保存検証が成立した。教師生成data v1は固定vLLM wheelのSHA不一致で課題処理前に停止し、教師データは未生成。詳細は[失敗証拠](artifacts/data_v1_failure_20261020.json)と[実行記録](SESSION_NOTES.md)。固定版パッケージをKaggle上で復元・保存検証後、ユーザー承認によりdata v2を一度再実行した。最新状況は[再実行証拠](artifacts/data_v2_retry_20261020.json)を参照する。GPU学習・課題全体の比較は未実行。
- 外部データとfork metadata、依存wheel・必要なPython、指定重み、teacher corpus、adapterが実行の先行入力。未生成のものを取得済みの証拠として扱わない。

## 解釈

2026-11-03に、修復済み教師を使ったv13の1 epoch完了を確認した。現在の編集だけを学習する全行検証と実更新、最終adapter保存は成立した。当時未検証だった課題解決数は11月8日の全件比較で確認した。旧学習とは損失対象のtoken範囲が異なる。 [v13学習完了の証拠](artifacts/retraining_20261103/v13/completion.json)

2026-11-02の調査で、旧v11 adapterは契約外の入力トークンも学習していたことを確認した。学習更新・保存の成立と、意図した教師による学習の成立は区別する。現状は編集操作だけを学習する仮説への反証と扱わない。 [原因調査](../../docs/surveys/exp005-adapter-loss-mask_20261102.md)

代表4課題のうち、Meltanoは元の修復検証、Qiskitは互換性修正版の検証、Sphinxはその保存済み結果のテスト名照合修正により、修正前の必要な失敗と正解適用後の成功が成立した。Databricksは外部サービスが必須のため理由付き除外を維持する。指定テストの欠損や全コマンドの失敗を合格へ読み替えていない。これは実行環境の修復確認であり、全課題での教師生成成立やGemmaの能力・追加学習の効果を示すものではない。

当初は分割・重複除外、編集操作への変換、loss mask、課題単位の再開と集計をローカルで検査した。ただし2026-11-02の調査で、loss maskのテスト用会話形式が実際のテンプレートと異なり、対象範囲の誤りを見逃していたと判明した。親の修復済み評価関数と抽出した関数の一致の検査とは分けて扱う。

2026-10-31にKaggleのL4×4で学習v11の1 epoch完了と保存出力を確認した。95 stepsからの継続、正の学習率による実更新、有限損失、8,192 tokenの逆伝播、最終adapterの全tensorの有限値と保存/再読込一致が成立した。[完了証拠](artifacts/training_completion_20261031.json)を参照。当時未実施だったadapter適用後の出力確率差はその後確認され、2026-11-02までに比較は213結果を保存した。ただし教師範囲の不具合があるため、これを契約どおりの学習効果の比較とは扱わない。

## ユーザー判断

- 2026-11-28のユーザー判断: **exp005 の現行 v13 学習済み重みを不採用とする。** 対象は[学習 V13 が保存した adapter](artifacts/retraining_20261103/v13/completion.json)。学習なしの対照、外部評価環境と課題別結果は次の比較で再利用する。
- 公開129件は学習なし55件・v13で4件、外部38件は15件・0件。両集合とも新規成功は0件で、対照で解けた計66件を失った。両条件とも全167件を評価した。[全件の対応集計](artifacts/adapter_partitions_20261107/aggregate.json)
- 実験化と実装は2026-10-14の依頼により承認された。
- 実験全体の完了、上位仮説の結論、公式提出については今回の判断の対象外。
- 今後の比較基準は親exp001を据え置く。実装だけでは更新しない。

## 次

v13 の追加評価・提出予定はない。学習なしの対照を使う次の比較は[戦略索引](../../backlog/KAGGLE_DIRECTION.md#未着手バックログ)を参照する。

## 2026-10-22 09:56 JST時点の履歴: 期限と入力接続の修復、途中保存の未成立

期限管理とSphinx索引の接続を修正し、286件の回帰テストを通過した。保存用v1は元data v4がKaggle入力へ接続されず、コピー前に失敗。v4出力APIからの直接取得方式を準備したが、全575課題の内容検証とdata v5再開は未実施。旧教師例267件はログ上の件数のままで、検証済み教師数に昇格しない。保存用v2の追加実行承認待ち。実験効果・採否は未判断。[実行証拠](artifacts/corpus_recovery_repair_20261022.json)。
