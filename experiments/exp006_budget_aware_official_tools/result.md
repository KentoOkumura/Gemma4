# exp006_budget_aware_official_tools 結果

## 仮説

固定Budget-Aware V10全文と公式toolsの単一agentで、保存済みexp001を上回る公開課題の解決数と全課題の生成時間条件を両立できるか。[requirements.md](requirements.md)を実験契約の正とする。

## 実行証拠

- 対照: [config.yaml](config.yaml)の`comparison`と、`assets/`へ固定したexp001の300秒再採点の課題別patch SHA・採点契約・比較表。exp004は補助比較。
- ローカル検証: [metrics.json](metrics.json)の`evidence.implementation_validation`。コマンドと検証範囲は[SESSION_NOTES.md](SESSION_NOTES.md)。
- [Kaggle Notebook](https://www.kaggle.com/code/kentookumura/exp006-budget-aware-official-tools-inference)のversion 1は全129課題の初回attemptを終了した。起動・送信内容の一致・実機・回収証拠は[metrics.json](metrics.json)の`evidence.execution_runs.v1`。実行終了は`evidence.development_evaluation.execution_finished`で管理する。
- 最終集計は[summary.json](artifacts/kaggle_v1/output/artifacts/summary.json)、課題別結果は[task_results.json](artifacts/kaggle_v1/output/artifacts/task_results.json)、対照との得失と計時は[comparison.json](artifacts/kaggle_v1/output/artifacts/comparison.json)。入力・モデル・実装の固定値は[manifest.json](artifacts/kaggle_v1/output/artifacts/manifest.json)、回収ファイルの照合は[verification.json](artifacts/kaggle_v1/verification.json)を参照する。

## 2026-10-26: 公開129課題の結果

| 構成 | 解決数 | 解決率 | exp006との差 |
| --- | ---: | ---: | ---: |
| exp006 Budget-Aware V10・公式tools | 51/129 | 39.53% | — |
| 主対照: exp001保存patchの共通環境・300秒再採点 | 54/129 | 41.86% | exp006が3件少ない |
| 補助対照: exp004 v7 | 42/129 | 32.56% | exp006が9件多い |

exp001との比較では追加成功8件、失った成功11件、共通成功43件。exp004との比較では追加成功14件、失った成功5件、共通成功37件。課題IDは上記comparisonの`gained_ids` / `lost_ids`を正とする。

| Repository | exp006 | exp001 | 差 |
| --- | ---: | ---: | ---: |
| FastAPI | 24/67 | 29/67 | −5 |
| Rich | 15/48 | 14/48 | +1 |
| Requests | 11/13 | 10/13 | +1 |
| HTTPX | 1/1 | 1/1 | 0 |

| 計時の対象 | 秒 | 時間 |
| --- | ---: | --- |
| 課題ごとの生成処理の合計 | 38,412.95 | 10時間40分13秒 |
| 共通準備などを含めた保守的な生成時間 | 39,297.48 | 10時間54分57秒 |
| 生成後の採点の合計 | 1,218.75 | 20分19秒 |
| Notebook内部計時 | 40,516.49 | 11時間15分16秒 |

生成時間は43,200秒以内で、約65分の余裕があった。共通準備803.12秒とその他処理81.41秒も生成側に含めている。Notebook内部計時はKaggle APIの`notebook_runtime_seconds`ではなく、API側の時間は未取得。再開なし・初回attemptのみで全課題が終了し、計時欠測と未採点課題はない。

未解決78件の終了分類は、通常の未解決44件、課題の時間上限19件、空patch12件、呼出し等の予算上限3件。これは優先順位を持つ排他的な分類であり、空patchの総数や時間上限到達の全件数とは同一ではない。

公式compileが通り、ZIP内の4ファイルは固定参照と一致した。再利用した共通環境監査は正解patchが129/129、空patchが2/129で成功する既知の状態を保持している。空patchで通る課題を分母から除外してスコアを上げていない。公式提出の結果は下の節を参照。

## 2026-10-26: 公式提出とKaggleシステムエラー

ユーザーの「提出してください」により、公開評価に使った同一ZIPをinference version 1の`submission.zip`として提出した。Kaggle上のルート出力を直接取得し、ZIP全体と内包4ファイルが検証済みのものと完全一致することを確認した。

初回ref `57662733`はCLIのHTTP 400と同時に作成され、APIの提出状態は`ERROR`だった。同じNotebook・version・ファイル・messageで1回再提出し、ref `57662791`も同じ`ERROR`で終了した。両方ともKaggleのエラー本文は`A system error. Please try resubmitting to resolve the error and contact Kaggle Support if it persists.`で、Public/Private LBは未取得。

提出番号を固定した監視でも両方のエラーを確認した。追加の再提出や継続監視は予約していない。これは公式評価の失敗記録であり、公開129課題の解決数を取り消したり、hidden評価の解決率を0としたりする根拠ではない。エラー本文だけからZIP・モデル・時間予算のどこに原因があるかは特定できない。

正の構造化記録は[metrics.json](metrics.json)の`submissions`と`evidence.official_submission_v1`、提出事実の照合は[初回](artifacts/submission_v1/submission_identity.json)と[再提出](artifacts/submission_v1/retry1/submission_identity.json)。時系列とコマンドは[SESSION_NOTES.md](SESSION_NOTES.md#2026-10-26-公式提出と再提出)を参照する。

## 2026-10-26: 提出エラーのDiscussion調査

[調査レポート](../../docs/surveys/gemma4-submission-system-errors_20261026.md)に主催者の回答と今回の証拠を照合した。10月22日の採点側障害の報告はあるが、今回のHTTP 400・即時ERRORが同じ障害か、運営の再実行対象かは未確認。保存済みversionのZIP取得に成功しており、ZIP内のディレクトリエントリも0件で、既知の出力未生成・ディレクトリエントリ混入の条件は確認されなかった。

原因を特定するため、2件の提出refによる運営ログ照合を推奨する。設定変更や追加提出の根拠は得られておらず、この調査では問い合わせ送信・再提出は行っていない。

### 同日追記: 手動提出でのZIP未検出とCPU Notebookからの受理

ユーザーが同じinference version 1を手動提出すると`Did not find output file 'submission.zip' in the submitted Notebook.`が出ると確認した。元のZIPは版指定のダウンロードでは取得できたため、「取得できる」ことと「提出処理が認識できる」ことを区別すべきだった。出力一覧にある`artifacts/submission.zip`を指定した1回の再試行もHTTP 400で、新しいrefは作成されなかった。

評価済みZIPをそのままコピーするCPU・offlineの[提出用Notebook](https://www.kaggle.com/code/kentookumura/exp006-budget-aware-official-tools-submission)を追加し、Kaggleで実行完了した。元ZIPと内包4ファイルの一致、ルート出力の一覧掲載、再取得SHAを確認し、ref `57663950`として提出が受理された。最初のref固定確認は`PENDING`、エラーなし、スコア未取得。構造化記録は[metrics.json](metrics.json)の当該提出と`evidence.official_submission_cpu_v1`、事実の照合は[preflight](artifacts/submission_cpu/preflight.json)と[submission_identity](artifacts/submission_cpu/submission_identity.json)。

同一ZIPで提出の受理まで進めたため、ZIP内容の変更やGPUでの再評価は不要だった。元Notebookで未検出になる内部原因は特定しておらず、開発出力数の多さが原因だったと断定しない。Discussion調査の現行結論も[追加確認](../../docs/surveys/gemma4-submission-system-errors_20261026.md#手動提出の情報を受けた追加確認と回避)へ更新した。

## 2026-10-27: 公式提出の採点結果

ユーザーの採点終了の連絡を受け、ref `57663950`を固定してKaggle APIで確認した。状態は`COMPLETE`、エラー本文なし、Public LBは**0.15**、Private LBは未公開。提出日時とmessageは提出受理時の証拠と一致した。[API確認結果](artifacts/submission_cpu/scoring_result_20261027.json)と[metrics.json](metrics.json)の`submissions[57663950]`を正とする。

exp001の公式提出ref `57041439`もPublic LBは0.15で、表示スコアでは同点だった。公開129課題ではexp006が51件、主対照exp001が54件であり、今回の固定構成が主対照を上回る証拠は得られなかった。同点からhidden課題の成功集合が同じだとは判断できない。

同一ZIPの公式採点まで正常に終了したため、CPU提出用NotebookによるZIP未検出エラーの回避を確認できた。元のinference Notebookで認識されなかった内部原因は未特定のまま。APIから採点完了時刻は取得できず、確認までの経過時間を実際の採点時間やhidden推論時間と解釈しない。時刻と確認間隔は[SESSION_NOTES.md](SESSION_NOTES.md#2026-10-27-公式提出の採点結果確認)を参照する。

## 2026-10-29: 同一ZIPの再提出

ユーザーの依頼に従い、前回採点済みref `57663950`と同じCPU submission Notebook version 1の`submission.zip`を1回再提出し、ref `57768077`として受理された。提出直後は`PENDING`、エラーなし、スコア未取得だった。最終結果は下の10月30日の比較を参照する。Kaggleから再取得したZIPが前回とバイト単位で一致し、内包4ファイルのSHA・保存版source・Notebook完了状態も照合した。[事前照合](artifacts/submission_repeat_20261029/preflight.json)、[提出番号の照合](artifacts/submission_repeat_20261029/submission_identity.json)、[metrics.json](metrics.json)の当該refを参照する。

同一構成の公式評価をもう1回得るための提出であり、promptや予算の変更、公開課題の再生成は行っていない。今回の提出記録にあるCVは最初の公開129課題の評価値で、独立した追加測定ではない。前回と今回を両方残し、スコアの高い方だけで改善を判断しない。提出日の間の評価環境変更は今回のZIP同一性検査だけでは除外できない。

## 2026-10-30: 再提出の採点結果と前回比較

再提出ref `57768077`は`COMPLETE`、Public LB **0.12**、エラー本文なしで正常終了した。前回ref `57663950`も同じAPI照会で`COMPLETE`・0.15のままと確認した。両方ともPrivate LBは未公開。提出日時とmessageはそれぞれ受理時の証拠と一致した。[API結果と比較値](artifacts/submission_repeat_20261029/scoring_result_20261030.json)、[metrics.json](metrics.json)の`submissions`と`evidence.official_submission_repeat_comparison`を参照する。

| 公式採点 | submission ref | Public LB | 前回との差 |
| --- | --- | ---: | ---: |
| 前回 | `57663950` | 0.15 | — |
| 同一ZIPの再提出 | `57768077` | 0.12 | −0.03 |

API表示値による2回の平均は0.135、観測範囲は0.12–0.15。同じCPU submission Notebook version 1・同じZIPでスコアが異なったことを、exp006自身の提出結果でも確認した。モデル・prompt・sampling・予算の変更はないため、今回の0.03低下を手法変更による性能悪化とは扱わない。一方、生成の確率性、実行時間、提出日の間の評価環境変更の寄与は分離できていない。

2回の表示スコアだけでは、平均性能や今後の変動幅を精度よく推定できず、主対照exp001との優劣も確定できない。0.15だけを代表値に選び直したり、過去の採点失敗を0点として平均へ含めたりしない。公開129課題の51件という結果は初回評価のままであり、今回再生成していない。

採点の正常終了を最初に確認したのは2026-10-30 12:06:33 UTC / 21:06:33 JST。実際の採点完了時刻はAPIから取得できていない。時系列は[SESSION_NOTES.md](SESSION_NOTES.md#2026-10-30-再提出の採点確認と比較)を参照する。

## 解釈

時間条件は満たしたが、55件以上という解決数の条件には4件届かず、初回の成功条件は未達。exp004より解決数は改善したものの、主対照のexp001を置き換える根拠にはならない。初回の公式Public LBもexp001と同点だった。ただし、単回の同点・公開課題3件差だけから平均性能が同等または劣るとは判断できない。

2026-10-27時点では不採用・終了を推奨したが、10月29日に同一agentの変動に関するDiscussionとユーザーの指摘を受け、単回結果に対して強すぎた推奨として撤回した。同一ZIPが0.15から0.10へ変わった[参加者報告](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/750350#3541468)や、同じ構成の2回実行で123課題中19課題の成否が変わった[公開比較](https://www.kaggle.com/competitions/gemma-4-developer-agent/discussion/747168)がある。前者は評価環境の変更も除外できず、他者の変動幅をexp006の変動幅として使うことはできない。10月30日に同じZIPの公式スコア0.15と0.12を確認したため、exp006自身にも実行間の差があることが分かった。現時点の結論は「初回の成功条件は未達、同一構成のスコア変動を観測、主対照との性能差は未確定」とする。

対照は修復前に生成したpatchの共通環境での再採点であり、新候補と生成条件が同一ではない。単回の履歴比較から、prompt単独の因果効果やBudget-Awareの各指示の効果は分離できない。上位仮説全体を棄却した結果とは扱わない。

## ユーザー判断

2026-10-30、ユーザーの「実験は完了とし、commitとpushしてください。」により、本実験の完了を確定した。公開評価51/129、同一ZIPの公式Public LB 0.15・0.12、単回比較と反復回数の限界を保持する。完了の承認であり、採用・不採用、主対照に対する優劣、上位仮説の支持・棄却を追加で確定しない。以下は完了判断前の履歴である。

2026-10-26の「完了しました」はKaggle実行終了の連絡として受け取り、実ファイルから終了を照合した。実験の採用・不採用・完了の判断は未確定。実装・実行の承認を採用判断とは扱わない。

同日の「提出してください」により、固定ZIPの公式提出を承認した。公開比較の推奨とは別に公式評価を試みたもので、実験の採否・完了判断ではない。

2026-10-27の「スコアリングが完了しました」は公式採点終了の連絡として確認・記録した。実験の採否・完了判断とは区別し、実験statusと代表スコアは変更していない。

2026-10-29の「ではもう一度提出してみてください」により、前回と同じZIPの公式再評価を1回追加した。10月30日の依頼に従い、その採点結果と前回比較を記録した。実験の不採用・完了は確定していない。

## 次

ユーザー判断により本実験は完了。追加実行・追加提出・監視の予定はない。再検討する場合は、ここに記録した結果と限界を引き継ぎ、追加比較の範囲を別途決める。
